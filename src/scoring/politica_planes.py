"""EduMatch · ¿Qué pasa si ofrecemos planes de pago al X % de familias con más riesgo?

Complementa al simulador de recordatorios (`proyeccion.simular_politica`): en vez de contactar,
se OFRECE un plan de pagos ajustado a cómo paga cada familia (`prescripcion.plan_recomendado`).

Para cada familia ofrecida (las de mayor `prob_mora`):
- Deuda vencida: con plan se espera recuperar Σ cuota × p^k (cada cuota se paga solo si se pagaron
  las anteriores, p = 1 − P(no pago)); sin plan, solo una fracción `recuperacion_sin_plan`.
- Pensiones de los meses restantes: un plan ajustado (pago dividido, quincenal o regularización)
  evita una fracción `efecto_preventivo` de los no pagos esperados.
- Solo cuenta lo de quienes ACEPTAN (`aceptacion`). Costo = gestión de cada oferta.

Todos los supuestos son explícitos y salen en la respuesta. Montos en Decimal.
"""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from . import predict, prescripcion, riesgo
from .features import cargar_csv, familia_mes, preparar, siguiente_mes
from .proyeccion import COSTO_HORA_COLECTURIA_USD, EFECTIVIDAD_CENTRAL

Q = Decimal("0.01")

# Supuestos (a validar en el piloto con el grupo de control):
ACEPTACION = 0.50  # fracción de familias que aceptan el plan ofrecido
RECUPERACION_SIN_PLAN = 0.25  # fracción de la deuda vencida que se recupera igual, sin plan, antes de junio
EFECTO_PREVENTIVO = EFECTIVIDAD_CENTRAL  # no pagos futuros evitados por pagar con un plan ajustado
MINUTOS_GESTION = 25  # llamada (10 min) + armar y aprobar el plan (15 min)


def _usd(x: Decimal) -> str:
    return str(x.quantize(Q, rounding=ROUND_HALF_UP))


def simular_planes(
    pct: float = 0.20,
    aceptacion: float = ACEPTACION,
    recuperacion_sin_plan: float = RECUPERACION_SIN_PLAN,
    efecto_preventivo: float = EFECTO_PREVENTIVO,
    minutos_gestion: float = MINUTOS_GESTION,
    detalle: int = 10,
) -> dict[str, Any]:
    """Ofrecer planes al `pct` de familias con más riesgo: cuánto se recupera hasta fin de año."""
    for nombre, v in (("pct", pct), ("aceptacion", aceptacion), ("recuperacion_sin_plan", recuperacion_sin_plan)):
        if not 0 <= v <= 1:
            raise ValueError(f"PARAMETRO_INVALIDO: {nombre}")
    if not 0 <= efecto_preventivo <= 1 or minutos_gestion < 0:
        raise ValueError("PARAMETRO_INVALIDO")
    p, e = cargar_csv()
    fm = familia_mes(preparar(p, e))
    mes = siguiente_mes(str(fm["mes"].max()))
    pasado = fm[fm["mes"] < mes]
    tasa, tasa_v = float(pasado["malo"].mean()), float(pasado["vencido"].mean())
    params = predict.params()
    restantes = predict._restantes(mes)
    hs = predict.historiales(fm, mes)
    evs = {rep: riesgo.evaluar(h, params, tasa, tasa_v) for rep, h in hs.items()}
    orden = sorted(evs, key=lambda r: (-evs[r].prob_mora, r))
    candidatas = orden[: round(len(orden) * pct)]
    ofrecidas: list[str] = []
    acc = Decimal(str(aceptacion))
    costo_oferta = Decimal(str(minutos_gestion)) / 60 * Decimal(str(COSTO_HORA_COLECTURIA_USD))
    tot_deuda = tot_rec_plan = tot_rec_base = tot_prev = Decimal(0)
    por_tipo: dict[str, int] = {}
    familias: list[dict[str, Any]] = []
    sin_plan_necesario = 0
    for rep in candidatas:
        h, ev = hs[rep], evs[rep]
        plan = prescripcion.plan_recomendado(ev, h, mes, restantes)
        if plan.tipo == "ESTANDAR":  # puntual u ocasional sin deuda: no se le ofrece un plan
            sin_plan_necesario += 1
            continue
        ofrecidas.append(rep)
        por_tipo[plan.tipo] = por_tipo.get(plan.tipo, 0) + 1
        deuda = prescripcion.deuda_vencida(h)
        p_np = Decimal(str(ev.prob_no_pago if ev.prob_no_pago is not None else ev.prob_mora))
        rec_plan = Decimal(0)
        if deuda > 0:
            pension = sorted(h, key=lambda m: m.mes)[-1].valor_total
            opciones = prescripcion.opciones_plan(deuda, pension, float(p_np), restantes)
            rec_plan = opciones[0].recuperacion_esperada if opciones else Decimal(0)
        rec_base = deuda * Decimal(str(recuperacion_sin_plan))
        valor = sorted(h, key=lambda m: m.mes)[-1].valor_total
        prev = valor * p_np * Decimal(str(efecto_preventivo)) * restantes
        tot_deuda += deuda
        tot_rec_plan += rec_plan
        tot_rec_base += rec_base
        tot_prev += prev
        incremental = acc * ((rec_plan - rec_base) + prev)
        familias.append(
            {
                "representante_codigo": rep,
                "nivel": ev.nivel,
                "prob_mora": ev.prob_mora,
                "plan": plan.tipo,
                "patron": plan.patron,
                "deuda_vencida_usd": _usd(deuda),
                "recuperacion_esperada_con_plan_usd": _usd(rec_plan),
                "recuperacion_esperada_sin_plan_usd": _usd(rec_base),
                "no_pagos_futuros_evitados_usd": _usd(prev),
                "beneficio_esperado_usd": _usd(incremental - costo_oferta),
            }
        )
    n = len(ofrecidas)
    recuperado = acc * ((tot_rec_plan - tot_rec_base) + tot_prev)
    costo = costo_oferta * n
    familias.sort(key=lambda f: -Decimal(str(f["beneficio_esperado_usd"])))
    recuperado_r = recuperado.quantize(Q, rounding=ROUND_HALF_UP)
    costo_r = costo.quantize(Q, rounding=ROUND_HALF_UP)
    return {
        "mes_inicio": mes,
        "meses_restantes": restantes,
        "familias_ofrecidas": n,
        "familias_candidatas": len(candidatas),
        "sin_plan_necesario": sin_plan_necesario,
        "pct_ofrecido": pct,
        "aceptan_esperadas": float((acc * n).quantize(Decimal("0.1"))),
        "planes_por_tipo": por_tipo,
        "deuda_vencida_en_juego_usd": _usd(tot_deuda),
        "usd_recuperados": str(recuperado_r),
        "de_deuda_vencida_usd": _usd(acc * (tot_rec_plan - tot_rec_base)),
        "de_no_pagos_futuros_evitados_usd": _usd(acc * tot_prev),
        "costo_usd": str(costo_r),
        "beneficio_neto_usd": str(recuperado_r - costo_r),
        "conviene": recuperado_r > costo_r,
        "top_familias": familias[:detalle],
        "supuestos": {
            "aceptacion": aceptacion,
            "recuperacion_sin_plan": recuperacion_sin_plan,
            "efecto_preventivo": efecto_preventivo,
            "minutos_gestion_por_oferta": minutos_gestion,
            "costo_hora_usd": COSTO_HORA_COLECTURIA_USD,
            "nota": (
                "Supuestos a validar en el piloto (grupo de control). Cada plan lo aprueba colecturía; "
                "el total mensual de la pensión no cambia, solo cómo y cuándo se paga."
            ),
        },
    }


def sensibilidad(
    pcts: tuple[float, ...] = (0.10, 0.20, 0.30), aceptaciones: tuple[float, ...] = (0.30, 0.50, 0.70)
) -> list[dict[str, Any]]:
    """Tabla pct × aceptación con el beneficio neto (para elegir a cuántas familias ofrecer)."""
    filas = []
    for pc in pcts:
        for ac in aceptaciones:
            r = simular_planes(pc, ac, detalle=0)
            filas.append(
                {
                    "pct_ofrecido": pc,
                    "aceptacion": ac,
                    "familias_ofrecidas": r["familias_ofrecidas"],
                    "usd_recuperados": r["usd_recuperados"],
                    "costo_usd": r["costo_usd"],
                    "beneficio_neto_usd": r["beneficio_neto_usd"],
                }
            )
    return filas
