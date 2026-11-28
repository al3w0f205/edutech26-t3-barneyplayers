"""EduMatch · Proyección de recaudo a varios meses y simulador de ROI.

- `proyectar_meses`: simula el resto del año lectivo (feb–jun) mes a mes. En cada mes
  sortea para cada familia si paga a tiempo, tarde o no paga según el modelo, agrega ese
  resultado a su historial y vuelve a puntuar (el riesgo evoluciona). Repite N veces
  (Monte Carlo) y devuelve el valor esperado y un rango del 90 %.
- `simular_roi`: cuánto dinero se evita perder si colecturía contacta a las `capacidad`
  familias de mayor riesgo y una fracción `efectividad` de esos contactos evita el no pago.
  Compara contra contactar a familias al azar (el valor que aporta el modelo).

Usa solo `riesgo.py` + parámetros JSON, igual que el backend.

Uso (desde la raíz del repo):  python -m src.scoring.proyeccion
"""

import random
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd

from . import predict, riesgo
from .features import cargar_csv, familia_mes, preparar, siguiente_mes

Q = Decimal("0.01")


def _usd(x: float | Decimal) -> str:
    return str(Decimal(str(x)).quantize(Q, rounding=ROUND_HALF_UP))


def _pct(valores: list[float], pct: float) -> float:
    v = sorted(valores)
    return v[min(len(v) - 1, max(0, int(round(pct * (len(v) - 1)))))]


def proyectar_meses(n_meses: int = 5, simulaciones: int = 300, semilla: int = 7) -> dict:
    p, e = cargar_csv()
    fm = familia_mes(preparar(p, e))
    params = predict.params()
    inicio = siguiente_mes(fm["mes"].max())
    meses = [inicio]
    for _ in range(n_meses - 1):
        meses.append(siguiente_mes(meses[-1]))
    base_hist = predict.historiales(fm, inicio)
    tasa, tasa_v = float(fm["malo"].mean()), float(fm["vencido"].mean())
    rng = random.Random(semilla)
    # resultados[mes] = lista (por simulación) de (facturado, a_tiempo, no_cobrado)
    resultados: dict[str, list[tuple[float, float, float]]] = {m: [] for m in meses}
    for _ in range(simulaciones):
        hist = {k: list(v) for k, v in base_hist.items()}
        for mes in meses:
            fact = a_tiempo = no_cob = 0.0
            for h in hist.values():
                ev = riesgo.evaluar(h, params, tasa_base=tasa, tasa_base_v=tasa_v)
                ult = h[-1]
                valor = float(ult.valor_total)
                u = rng.random()
                vencido = u < (ev.prob_no_pago or 0.0)
                tardio = not vencido and u < ev.prob_mora
                fact += valor
                no_cob += valor if vencido else 0.0
                a_tiempo += 0.0 if (vencido or tardio) else valor
                h.append(riesgo.MesFamilia(mes, vencido, tardio, ult.valor_total, ult.hijos))
            resultados[mes].append((fact, a_tiempo, no_cob))
    salida = []
    for mes in meses:
        fact = resultados[mes][0][0]
        at = [r[1] for r in resultados[mes]]
        nc = [r[2] for r in resultados[mes]]
        salida.append(
            {
                "mes": mes,
                "facturacion_usd": _usd(fact),
                "recaudo_a_tiempo_usd": _usd(sum(at) / len(at)),
                "recaudo_a_tiempo_rango90_usd": [_usd(_pct(at, 0.05)), _usd(_pct(at, 0.95))],
                "no_cobrado_usd": _usd(sum(nc) / len(nc)),
                "no_cobrado_rango90_usd": [_usd(_pct(nc, 0.05)), _usd(_pct(nc, 0.95))],
                "pct_cobrado": round((1 - sum(nc) / len(nc) / fact) * 100, 1),
            }
        )
    total_fact = sum(Decimal(m["facturacion_usd"]) for m in salida)
    total_nc = sum(Decimal(m["no_cobrado_usd"]) for m in salida)
    return {
        "meses": salida,
        "total": {
            "facturacion_usd": _usd(total_fact),
            "no_cobrado_usd": _usd(total_nc),
            "pct_cobrado": float(((1 - total_nc / total_fact) * 100).quantize(Decimal("0.1"))),
        },
        "supuestos": (
            f"{simulaciones} simulaciones Monte Carlo; pensiones constantes; sin intervención de "
            "colecturía (escenario base). El riesgo de cada familia se recalcula mes a mes."
        ),
    }


def simular_roi(capacidad: int = 25, efectividad: float = 0.30, scores: pd.DataFrame | None = None) -> dict:
    """USD de no pago evitados contactando a las familias priorizadas vs. al azar (mes objetivo).

    `efectividad`: fracción de familias contactadas que, gracias al contacto, sí pagan.
    Es un supuesto: debe calibrarse con la entrevista o con el piloto.
    """
    if not 0 <= efectividad <= 1:
        raise ValueError("EFECTIVIDAD_INVALIDA")
    s = predict.scorear(capacidad=capacidad) if scores is None else scores
    val = [Decimal(str(v)) for v in s["valor_total"]]
    pnp = [Decimal(str(p)) for p in s["prob_no_pago"]]
    perdida = [v * p for v, p in zip(val, pnp, strict=True)]
    elegidas = [i for i, c in enumerate(s["contactar"]) if c]
    n = len(elegidas)
    ef = Decimal(str(efectividad))
    evitado_modelo = sum((perdida[i] for i in elegidas), Decimal(0)) * ef
    evitado_azar = (sum(perdida, Decimal(0)) / len(perdida)) * n * ef if perdida else Decimal(0)
    morosos_esperados = sum((pnp[i] for i in elegidas), Decimal(0))
    return {
        "mes_objetivo": s["mes_objetivo"].iloc[0],
        "familias_contactadas": n,
        "efectividad_supuesta": efectividad,
        "no_pagos_esperados_entre_contactadas": float(morosos_esperados.quantize(Decimal("0.1"))),
        "usd_evitados_con_modelo": _usd(evitado_modelo),
        "usd_evitados_contactando_al_azar": _usd(evitado_azar),
        "mejora_vs_azar": float((evitado_modelo / evitado_azar).quantize(Decimal("0.1"))) if evitado_azar else None,
        "usd_evitados_anual_estimado": _usd(evitado_modelo * 10),  # 10 pensiones por año lectivo
        "nota": "La efectividad es un supuesto; ajústala con la entrevista a colecturía o el piloto.",
    }


if __name__ == "__main__":
    import json

    print(json.dumps(simular_roi(), indent=2, ensure_ascii=False))
    print(json.dumps(proyectar_meses(), indent=2, ensure_ascii=False))
