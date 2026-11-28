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
from typing import Any

import pandas as pd

from . import predict, riesgo
from .features import cargar_csv, familia_mes, preparar, siguiente_mes

Q = Decimal("0.01")

# Efectividad de un contacto preventivo (fracción de no pagos evitados). Verificado en texto completo
# (docs/ml/investigacion.md §2): Cadena & Schoar 2011 (SMS 3 días antes) ≈ 13-14 %; Bursztyn et al.
# 2019 ≈ 7 %; a escala (DellaVigna & Linos 2022, Econometrica) los nudges logran ~1/4 del efecto
# publicado en revistas. Rango: 3 % pesimista, 9 % central, 15 % optimista (contacto personalizado).
EFECTIVIDAD_PESIMISTA, EFECTIVIDAD_CENTRAL, EFECTIVIDAD_OPTIMISTA = 0.03, 0.09, 0.15


def _usd(x: float | Decimal) -> str:
    return str(Decimal(str(x)).quantize(Q, rounding=ROUND_HALF_UP))


def _pct(valores: list[float], pct: float) -> float:
    v = sorted(valores)
    return v[min(len(v) - 1, max(0, int(round(pct * (len(v) - 1)))))]


def proyectar_meses(
    n_meses: int = 5, simulaciones: int = 300, semilla: int = 7, politica: dict[str, Any] | None = None
) -> dict[str, Any]:
    """`politica` (opcional) = {"cobertura": niveles contactados, "efecto": fracción de atrasos y
    no pagos evitados entre los contactados, "costo_contacto": USD por contacto, "descuento":
    fracción de la pensión descontada a quien paga a tiempo y fue contactado}."""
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
    costos: list[float] = []
    cobertura = set((politica or {}).get("cobertura", ()))
    efecto = float((politica or {}).get("efecto", 0.0))
    costo_contacto = float((politica or {}).get("costo_contacto", 0.0))
    descuento = float((politica or {}).get("descuento", 0.0))
    for _ in range(simulaciones):
        hist = {k: list(v) for k, v in base_hist.items()}
        costo_sim = 0.0
        for mes in meses:
            fact = a_tiempo = no_cob = 0.0
            for h in hist.values():
                ev = riesgo.evaluar(h, params, tasa_base=tasa, tasa_base_v=tasa_v)
                ult = h[-1]
                valor = float(ult.valor_total)
                u = rng.random()
                p_np, p_m = ev.prob_no_pago or 0.0, ev.prob_mora
                contactada = ev.nivel in cobertura
                if contactada:
                    p_np, p_m = p_np * (1 - efecto), p_m * (1 - efecto)
                    costo_sim += costo_contacto
                vencido = u < p_np
                tardio = not vencido and u < p_m
                if contactada and not (vencido or tardio):
                    costo_sim += valor * descuento
                fact += valor
                no_cob += valor if vencido else 0.0
                a_tiempo += 0.0 if (vencido or tardio) else valor
                h.append(riesgo.MesFamilia(mes, vencido, tardio, ult.valor_total, ult.hijos))
            resultados[mes].append((fact, a_tiempo, no_cob))
        costos.append(costo_sim)
    salida: list[dict[str, Any]] = []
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
    total_fact = sum((Decimal(m["facturacion_usd"]) for m in salida), Decimal(0))
    total_nc = sum((Decimal(m["no_cobrado_usd"]) for m in salida), Decimal(0))
    return {
        "meses": salida,
        "total": {
            "facturacion_usd": _usd(total_fact),
            "no_cobrado_usd": _usd(total_nc),
            "pct_cobrado": float(((1 - total_nc / total_fact) * 100).quantize(Decimal("0.1"))),
        },
        "costo_politica_usd": _usd(sum(costos) / len(costos)) if politica else "0.00",
        "supuestos": (
            f"{simulaciones} simulaciones Monte Carlo; pensiones constantes; sin intervención de "
            "colecturía (escenario base). El riesgo de cada familia se recalcula mes a mes."
        ),
    }


def simular_roi(
    capacidad: int = 25, efectividad: float = EFECTIVIDAD_CENTRAL, scores: pd.DataFrame | None = None
) -> dict[str, Any]:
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
        "sensibilidad_usd_evitados_mes": {
            f"{int(e * 100)}%": _usd(sum((perdida[i] for i in elegidas), Decimal(0)) * Decimal(str(e)))
            for e in (EFECTIVIDAD_PESIMISTA, EFECTIVIDAD_CENTRAL, EFECTIVIDAD_OPTIMISTA)
        },
        "nota": (
            "Efectividad 3-15 % (central 9 %) según experimentos de recordatorios corregidos por escala "
            "(docs/ml/investigacion.md); "
            "medir la real con el grupo de control aleatorio del piloto."
        ),
    }


# Costo por contacto en Ecuador (investigacion.md §2-bis): WhatsApp Business "utility" para
# "Rest of Latin America" USD 0.0113/mensaje (Meta, oct-2026); SMS masivo ~USD 0.04 + IVA 15 %;
# llamada: minutos de colecturía × costo hora (SBU 2026 USD 482 + cargas ≈ USD 2.7/h).
COSTO_HORA_COLECTURIA_USD = 2.7
COSTO_CANAL_USD = {"whatsapp": 0.0113, "sms": 0.046}


def simular_politica(
    cobertura: tuple[str, ...] = ("AMARILLO", "ROJO"),
    canal: str = "whatsapp",
    descuento: float = 0.0,
    efectividad: float = EFECTIVIDAD_CENTRAL,
    n_meses: int = 5,
    simulaciones: int = 200,
) -> dict[str, Any]:
    """¿Qué pasa si...? Compara el resto del año sin acción vs con una política de cobranza.

    Misma semilla en ambos escenarios (comparación pareada). Con descuento por pronto pago se
    suma el efecto del incentivo (Cadena & Schoar 2011: comparable al del recordatorio).
    """
    if canal not in ("llamada", *COSTO_CANAL_USD) or not 0 <= descuento <= 0.2 or not 0 <= efectividad <= 1:
        raise ValueError("PARAMETROS_INVALIDOS")
    costo = COSTO_HORA_COLECTURIA_USD * 10 / 60 if canal == "llamada" else COSTO_CANAL_USD[canal]
    efecto = efectividad + (EFECTO_DESCUENTO if descuento > 0 else 0.0)
    pol = {"cobertura": cobertura, "efecto": min(efecto, 0.9), "costo_contacto": costo, "descuento": descuento}
    base = proyectar_meses(n_meses, simulaciones)
    con = proyectar_meses(n_meses, simulaciones, politica=pol)
    nc_b, nc_p = Decimal(base["total"]["no_cobrado_usd"]), Decimal(con["total"]["no_cobrado_usd"])
    costo_p = Decimal(con["costo_politica_usd"])
    return {
        "politica": {**pol, "canal": canal, "cobertura": list(cobertura)},
        "sin_accion": base["total"],
        "con_politica": con["total"],
        "usd_recuperados": _usd(nc_b - nc_p),
        "costo_usd": _usd(costo_p),
        "beneficio_neto_usd": _usd(nc_b - nc_p - costo_p),
        "meses": [
            {
                "mes": a["mes"],
                "no_cobrado_sin_accion": a["no_cobrado_usd"],
                "no_cobrado_con_politica": b["no_cobrado_usd"],
            }
            for a, b in zip(base["meses"], con["meses"], strict=True)
        ],
        "nota": "Efectos según investigacion.md §2 (supuestos); medir el real con el grupo de control.",
    }


EFECTO_DESCUENTO = 0.03  # efecto adicional del incentivo por pronto pago (supuesto conservador)


def capacidad_optima(
    efectividad: float = EFECTIVIDAD_CENTRAL,
    minutos_por_contacto: float = 10.0,
    costo_hora_usd: float = COSTO_HORA_COLECTURIA_USD,
    scores: pd.DataFrame | None = None,
    canal: str = "llamada",
) -> dict[str, Any]:
    """¿A cuántas familias conviene contactar este mes, y por qué canal?

    Beneficio de contactar a una familia = valor mensual × P(no pago) × efectividad.
    Costo = mensaje automático (WhatsApp/SMS) o minutos de colecturía × costo por hora (llamada).
    Se contacta en orden de prioridad (rojo → amarillo, por probabilidad) mientras el beneficio
    marginal supere el costo.
    """
    if not 0 <= efectividad <= 1 or minutos_por_contacto < 0 or costo_hora_usd < 0:
        raise ValueError("PARAMETROS_INVALIDOS")
    if canal not in ("llamada", *COSTO_CANAL_USD):
        raise ValueError("CANAL_INVALIDO")
    s = predict.scorear() if scores is None else scores
    s = s[s["semaforo"] != "verde"].sort_values(["prob_mora", "representante_codigo"], ascending=[False, True])
    if canal == "llamada":
        costo = Decimal(str(minutos_por_contacto)) / 60 * Decimal(str(costo_hora_usd))
    else:
        costo = Decimal(str(COSTO_CANAL_USD[canal]))
    ef = Decimal(str(efectividad))
    beneficios = [
        Decimal(str(v)) * Decimal(str(p)) * ef for v, p in zip(s["valor_total"], s["prob_no_pago"], strict=True)
    ]
    neto, mejor_n, mejor_neto, curva = Decimal(0), 0, Decimal(0), []
    for n, b in enumerate(beneficios, start=1):
        neto += b - costo
        if neto > mejor_neto:
            mejor_n, mejor_neto = n, neto
        if n in (5, 10, 15, 20, 25, 30, 40, 50) or n == len(beneficios):
            curva.append({"contactos": n, "ahorro_neto_usd": _usd(neto)})
    return {
        "contactos_recomendados": mejor_n,
        "ahorro_neto_mensual_usd": _usd(mejor_neto),
        "costo_por_contacto_usd": _usd(costo),
        "candidatas_amarillo_rojo": len(beneficios),
        "curva": curva,
        "supuestos": {
            "canal": canal,
            "efectividad": efectividad,
            "minutos_por_contacto": minutos_por_contacto,
            "costo_hora_usd": costo_hora_usd,
        },
    }
