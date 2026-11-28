"""EduMatch · Scoring de mora — evaluación en lote de todas las familias.

Usa el mismo scorer puro (`riesgo.py`) y los parámetros JSON que consumirá el backend,
así que este servicio y `app/domain` dan exactamente el mismo resultado.

Uso (desde la raíz del repo):  python -m src.scoring.predict
"""

import json
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd

from . import riesgo
from .features import cargar_csv, familia_mes, preparar, siguiente_mes
from .train import MODELS_DIR

PARAMS_PATH = MODELS_DIR / "modelo_mora.json"
_cache: dict = {}


def params() -> dict:
    if "p" not in _cache:
        _cache["p"] = json.loads(PARAMS_PATH.read_text())
    return _cache["p"]


def recargar_modelo():
    _cache.clear()


def _frase(textos) -> str:
    t = "; ".join(textos)
    return t[:1].upper() + t[1:] + "."


def historiales(fm: pd.DataFrame, mes_objetivo: str) -> dict[str, list[riesgo.MesFamilia]]:
    """Convierte la tabla familia-mes en el historial que recibe el scorer (solo meses < objetivo)."""
    pasado = fm[fm["mes"] < mes_objetivo]
    out: dict[str, list[riesgo.MesFamilia]] = {}
    for r in pasado.itertuples(index=False):
        out.setdefault(r.representante_codigo, []).append(
            riesgo.MesFamilia(
                mes=r.mes,
                vencido=bool(r.vencido),
                tardio=bool(r.tardio),
                valor_total=Decimal(str(r.valor_total)),
                hijos=int(r.hijos),
                dia_pago_max=None if pd.isna(r.dia_pago_max) else int(r.dia_pago_max),
            )
        )
    return out


def scorear(
    pensiones=None, estudiantes=None, mes_objetivo: str | None = None, capacidad: int | None = None
) -> pd.DataFrame:
    """Una fila por familia con score, semáforo, factores (con código) y acción sugerida.

    `capacidad`: cuántas familias puede contactar colecturía este mes. Marca `contactar=True`
    y `prioridad` (1..capacidad) en las primeras según `riesgo.priorizar`.
    """
    if pensiones is None:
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
    hs = historiales(fm, mes_objetivo)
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


def proyeccion_recaudo(scores: pd.DataFrame) -> dict:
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
