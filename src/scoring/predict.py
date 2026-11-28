"""EduMatch · Scoring de mora — evaluación en lote de todas las familias.

Usa el mismo scorer puro (`riesgo.py`) y los parámetros JSON que consumirá el backend,
así que este servicio y `app/domain` dan exactamente el mismo resultado.

Uso (desde la raíz del repo):  python -m src.scoring.predict
"""

import json
from collections.abc import Iterable, Sequence
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import pandas as pd

from . import prescripcion, riesgo
from .features import cargar_csv, familia_mes, preparar, siguiente_mes
from .train import MODELS_DIR

PARAMS_PATH = MODELS_DIR / "modelo_mora.json"
_cache: dict[str, Any] = {}


def params() -> dict[str, Any]:
    if "p" not in _cache:
        _cache["p"] = json.loads(PARAMS_PATH.read_text())
    p: dict[str, Any] = _cache["p"]
    return p


def recargar_modelo() -> None:
    _cache.clear()


def _frase(textos: Iterable[str]) -> str:
    t = "; ".join(textos)
    return t[:1].upper() + t[1:] + "."


def historiales(
    fm: pd.DataFrame, mes_objetivo: str, eventos: list[dict[str, Any]] | None = None
) -> dict[str, list[riesgo.MesFamilia]]:
    """Convierte la tabla familia-mes en el historial que recibe el scorer (solo meses < objetivo).

    `eventos`: señales de comportamiento que registra el backend, p. ej.
    `{"representante_codigo": "REP-001", "mes": "2026-01", "promesa_incumplida": true}`.
    """
    ev_idx: dict[tuple[str, str], dict[str, bool]] = {}
    for e in eventos or []:
        k = (str(e["representante_codigo"]).upper(), str(e["mes"]))
        d = ev_idx.setdefault(k, {"promesa_incumplida": False, "abono_parcial": False})
        d["promesa_incumplida"] |= bool(e.get("promesa_incumplida", False))
        d["abono_parcial"] |= bool(e.get("abono_parcial", False))
    pasado = fm[fm["mes"] < mes_objetivo]
    out: dict[str, list[riesgo.MesFamilia]] = {}
    for r in pasado.to_dict("records"):
        rep, mes = str(r["representante_codigo"]), str(r["mes"])
        dia = r["dia_pago_max"]
        out.setdefault(rep, []).append(
            riesgo.MesFamilia(
                mes=mes,
                vencido=bool(r["vencido"]),
                tardio=bool(r["tardio"]),
                valor_total=Decimal(str(r["valor_total"])),
                hijos=int(r["hijos"]),
                dia_pago_max=None if pd.isna(dia) else int(dia),
                **ev_idx.get((rep, mes), {}),
            )
        )
    return out


def scorear(
    pensiones: pd.DataFrame | None = None,
    estudiantes: pd.DataFrame | None = None,
    mes_objetivo: str | None = None,
    capacidad: int | None = None,
    eventos: list[dict[str, Any]] | None = None,
) -> pd.DataFrame:
    """Una fila por familia con score, semáforo, factores (con código) y acción sugerida.

    `capacidad`: cuántas familias puede contactar colecturía este mes. Marca `contactar=True`
    y `prioridad` (1..capacidad) en las primeras según `riesgo.priorizar`.
    """
    if pensiones is None or estudiantes is None:
        pensiones, estudiantes = cargar_csv()
    fm = familia_mes(preparar(pensiones, estudiantes))
    if fm.empty:
        raise ValueError("No hay meses cerrados en el historial")
    mes_objetivo = mes_objetivo or siguiente_mes(fm["mes"].max())
    pasado = fm[fm["mes"] < mes_objetivo]
    if pasado.empty:
        raise ValueError(f"No hay historial antes de {mes_objetivo}")
    tasa, tasa_v = float(pasado["malo"].mean()), float(pasado["vencido"].mean())
    p = params()
    hs = historiales(fm, mes_objetivo, eventos)
    evs = {rep: riesgo.evaluar(hist, p, tasa_base=tasa, tasa_base_v=tasa_v) for rep, hist in hs.items()}
    orden = riesgo.priorizar(evs, capacidad if capacidad is not None else len(evs))
    prioridad = {rep: i + 1 for i, rep in enumerate(orden)}
    filas = []
    for rep, hist in hs.items():
        ev = evs[rep]
        ult = max(hist, key=lambda m: m.mes)
        filas.append(
            {
                "representante_codigo": rep,
                "mes_objetivo": mes_objetivo,
                "prob_mora": ev.prob_mora,
                "prob_no_pago": ev.prob_no_pago,
                "confianza": ev.confianza,
                "revision_humana": ev.revision_humana,
                "score": ev.score,
                "semaforo": ev.nivel.lower(),
                "nivel": ev.nivel,
                "accion_sugerida": ev.accion_sugerida,
                "factores": [{"code": f.code, "texto": f.texto} for f in ev.factores],
                "explicacion": _frase(f.texto for f in ev.factores),
                "meses_obs": len(hist),
                "hijos": ult.hijos,
                "valor_total": float(ult.valor_total),
                "modelo_version": ev.modelo_version,
                "ajuste_regla": ev.ajuste_regla,
                "prioridad": prioridad.get(rep),
                "contactar": rep in prioridad,
                "meta_para_bajar": (
                    None
                    if ev.nivel == riesgo.NIVEL_VERDE
                    else riesgo.meta_para_bajar(ev, riesgo.contrafactual(hist, p, tasa, tasa_v, max_meses=6))
                ),
            }
        )
    return (
        pd.DataFrame(filas)
        .sort_values(["prob_mora", "representante_codigo"], ascending=[False, True])
        .reset_index(drop=True)
    )


def accion_familia(
    representante: str,
    nombre_contacto: str = "colecturía",
    colegio: str = "la institución",
    feriados: Sequence[date] = riesgo.FERIADOS_NACIONALES,
    descuento_pct: Decimal = prescripcion.DESCUENTO_PRONTO_PAGO,
) -> dict[str, Any]:
    """Todo lo que colecturía o el chatbot necesitan para actuar sobre una familia este mes.

    `descuento_pct`: descuento por pronto pago del colegio (fracción, 0.03 = 3 %) con el que se
    valora la acción DESCUENTO_PRONTO_PAGO en `mejor_accion`.
    """
    pensiones, estudiantes = cargar_csv()
    fm = familia_mes(preparar(pensiones, estudiantes))
    mes_objetivo = siguiente_mes(fm["mes"].max())
    hist = historiales(fm, mes_objetivo).get(representante.upper())
    if not hist:
        raise KeyError(representante)
    pasado = fm[fm["mes"] < mes_objetivo]
    tasa, tasa_v = float(pasado["malo"].mean()), float(pasado["vencido"].mean())
    p = params()
    ev = riesgo.evaluar(hist, p, tasa, tasa_v)
    esc = riesgo.contrafactual(hist, p, tasa, tasa_v, max_meses=6)
    meta = riesgo.meta_para_bajar(ev, esc)
    fecha = riesgo.fecha_contacto(mes_objetivo, ev.nivel, feriados)
    ult = max(hist, key=lambda m: m.mes)
    limite = f"{riesgo.DIA_LIMITE} de {_MESES[int(mes_objetivo[5:]) - 1]}"
    return {
        "representante_codigo": representante.upper(),
        "mes_objetivo": mes_objetivo,
        "score": ev.score,
        "nivel": ev.nivel,
        "accion_sugerida": ev.accion_sugerida,
        "revision_humana": ev.revision_humana,
        "factores": [{"code": f.code, "texto": f.texto} for f in ev.factores],
        "escenarios_pagando_a_tiempo": [{"meses": e.meses_a_tiempo, "score": e.score, "nivel": e.nivel} for e in esc],
        "meta_para_bajar": meta,
        "fecha_contacto": None if fecha is None else fecha.isoformat(),
        "en_grupo_control": riesgo.en_grupo_control(representante.upper()),
        "borrador_mensaje": None
        if fecha is None
        else riesgo.plantilla_mensaje(ev, ult.valor_total, nombre_contacto, colegio, limite, meta),
        "politica_contacto": riesgo.POLITICA_CONTACTO,
        "mejor_accion": prescripcion.como_dict(
            prescripcion.mejor_accion(ev, hist, meses_restantes=_restantes(mes_objetivo), descuento_pct=descuento_pct)
        ),
        "riesgo_retiro": prescripcion.como_dict(prescripcion.riesgo_retiro(ev, hist, _restantes(mes_objetivo))),
        "plan_recomendado": prescripcion.plan_como_dict(
            prescripcion.plan_recomendado(ev, hist, mes_objetivo, _restantes(mes_objetivo))
        ),
    }


def _restantes(mes_objetivo: str) -> int:
    """Pensiones que quedan en el año lectivo (régimen Sierra: septiembre–junio), incluido el mes objetivo."""
    m = int(mes_objetivo[5:])
    return (6 - m + 1) if m <= 6 else (12 - m + 1) + 6


def riesgo_retiro_colegio(min_nivel: str = "MEDIO") -> dict[str, Any]:
    """Familias en riesgo de retiro, con pensiones en juego (indicador heurístico, sin validar)."""
    pensiones, estudiantes = cargar_csv()
    fm = familia_mes(preparar(pensiones, estudiantes))
    mes_objetivo = siguiente_mes(fm["mes"].max())
    pasado = fm[fm["mes"] < mes_objetivo]
    tasa, tasa_v = float(pasado["malo"].mean()), float(pasado["vencido"].mean())
    p = params()
    orden = {"BAJO": 0, "MEDIO": 1, "ALTO": 2}
    familias = []
    for rep, hist in historiales(fm, mes_objetivo).items():
        r = prescripcion.riesgo_retiro(riesgo.evaluar(hist, p, tasa, tasa_v), hist, _restantes(mes_objetivo))
        if orden[r.nivel] >= orden[min_nivel]:
            familias.append({"representante_codigo": rep, **prescripcion.como_dict(r)})
    familias.sort(key=lambda f: (-orden[f["nivel"]], -f["puntos"], f["representante_codigo"]))
    return {
        "mes_objetivo": mes_objetivo,
        "familias": len(familias),
        "estudiantes": sum(f["hijos"] for f in familias),
        "usd_en_juego": str(sum((Decimal(f["valor_en_juego_usd"]) for f in familias), Decimal(0))),
        "detalle": familias,
        "nota": (
            "Indicador heurístico (sin datos de retiros para validar). "
            "Sirve para priorizar acompañamiento, nunca para sancionar."
        ),
    }


_MESES = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]


def proyeccion_recaudo(scores: pd.DataFrame) -> dict[str, Any]:
    """Proyección del mes objetivo para la dirección (montos en Decimal, devueltos como texto)."""
    q = Decimal("0.01")
    valores = [Decimal(str(v)) for v in scores["valor_total"]]
    total = sum(valores, Decimal(0))
    atraso = sum((v * Decimal(str(p)) for v, p in zip(valores, scores["prob_mora"], strict=True)), Decimal(0))
    no_pago = sum((v * Decimal(str(p)) for v, p in zip(valores, scores["prob_no_pago"], strict=True)), Decimal(0))
    a_tiempo = (total - atraso).quantize(q, rounding=ROUND_HALF_UP)
    return {
        "mes_objetivo": scores["mes_objetivo"].iloc[0],
        "familias": int(len(scores)),
        "por_semaforo": scores["semaforo"].value_counts().to_dict(),
        "por_confianza": scores["confianza"].value_counts().to_dict(),
        "facturacion_usd": str(total.quantize(q)),
        "recaudo_a_tiempo_esperado_usd": str(a_tiempo),
        "usd_con_riesgo_de_atraso": str((total - a_tiempo).quantize(q)),
        "usd_probablemente_no_cobrado": str(no_pago.quantize(q, rounding=ROUND_HALF_UP)),
        "pct_recaudo_a_tiempo": float((a_tiempo / total * 100).quantize(Decimal("0.1"))) if total else None,
        "pct_cobrado_en_el_mes": float(((total - no_pago) / total * 100).quantize(Decimal("0.1"))) if total else None,
    }


if __name__ == "__main__":
    s = scorear()
    print(proyeccion_recaudo(s))
    print(
        s.head(10)[["representante_codigo", "score", "semaforo", "accion_sugerida", "explicacion"]].to_string(
            index=False
        )
    )
