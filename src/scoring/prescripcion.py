"""EduMatch · Motor prescriptivo: la mejor acción para cada familia y su riesgo de retiro.

Puro (solo biblioteca estándar), igual que `riesgo.py`, para que el backend lo copie a
`app/domain`. El modelo PREDICE (probabilidades calibradas); este módulo DECIDE qué acción
sugerir comparando el valor esperado de cada una. La IA nunca decide montos: los planes de pago
se calculan aquí de forma determinista con Decimal y una persona aprueba (AGENTS.md reglas 2, 6, 8).

Valor esperado de una acción = valor mensual × P(no pago) × efecto de la acción − costo.
Efectos (fracción de no pagos evitados) según investigacion.md §2:
- recordatorio automático (WhatsApp):  9 % (central, corregido por escala)
- llamada personal de colecturía:      15 % (contacto personalizado, Karlan et al.)
- descuento por pronto pago:            12 % (Cadena & Schoar 2011: incentivo ≈ SMS; supuesto)
El descuento cuesta: se paga a TODOS los que pagan a tiempo con la oferta, no solo a los
"rescatados". Por eso casi nunca conviene para familias de bajo riesgo.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from typing import Any

from .riesgo import NIVEL_ROJO, NIVEL_VERDE, Evaluacion, MesFamilia

Q = Decimal("0.01")
PENSIONES_POR_ANIO = 10

ACCIONES: dict[str, dict[str, Decimal]] = {
    "SIN_ACCION": {"efecto": Decimal("0"), "costo": Decimal("0")},
    "RECORDATORIO_WHATSAPP": {"efecto": Decimal("0.09"), "costo": Decimal("0.0113")},
    "LLAMADA_PERSONAL": {"efecto": Decimal("0.15"), "costo": Decimal("0.45")},
    "DESCUENTO_PRONTO_PAGO": {"efecto": Decimal("0.12"), "costo": Decimal("0.0113")},
}
DESCUENTO_PRONTO_PAGO = Decimal("0.03")  # 3 % sobre la pensión; lo define el colegio


@dataclass(frozen=True)
class OpcionPlan:
    cuotas: int
    valor_cuota: Decimal
    prob_cumplimiento: float
    recuperacion_esperada: Decimal


@dataclass(frozen=True)
class Recomendacion:
    accion: str
    valor_esperado_usd: Decimal
    alternativas: tuple[tuple[str, Decimal], ...]
    plan_sugerido: OpcionPlan | None
    opciones_plan: tuple[OpcionPlan, ...]
    deuda_vencida_usd: Decimal
    requiere_aprobacion_humana: bool
    motivo: str


def _usd(x: Decimal) -> Decimal:
    return x.quantize(Q, rounding=ROUND_HALF_UP)


def deuda_vencida(historial: Sequence[MesFamilia]) -> Decimal:
    """Pensiones vencidas acumuladas (aprox.: valor familiar de cada mes vencido)."""
    return _usd(sum((m.valor_total for m in historial if m.vencido), Decimal(0)))


def opciones_plan(
    deuda: Decimal, valor_mensual: Decimal, prob_no_pago: float, meses_restantes: int = 5
) -> tuple[OpcionPlan, ...]:
    """Planes de convenio que se suman a la pensión del mes (cálculo determinista, Decimal).

    Reglas del convenio (las fija el colegio; aquí los valores por defecto):
    - la cuota extra no supera una pensión mensual (asequible): n ≥ ⌈deuda / pensión⌉;
    - el plan termina dentro del año lectivo: n ≤ meses_restantes (si no cabe, se ofrece igual el
      mínimo asequible y la aprobación humana decide).
    Probabilidad de pagar cada mes = 1 − P(no pago) del modelo; la cuota k se cobra si se pagaron
    las anteriores: recuperación esperada = Σ_k cuota × p^k; P(cumplir todo) = p^n.
    """
    if deuda <= 0 or valor_mensual <= 0:
        return ()
    n_min = max(1, int((deuda / valor_mensual).to_integral_value(rounding=ROUND_CEILING)))
    n_max = max(n_min, meses_restantes)
    p = 1 - prob_no_pago
    out = []
    for n in range(n_min, n_max + 1):
        cuota = _usd(deuda / n)
        recup = sum((cuota * Decimal(str(p**k)) for k in range(1, n + 1)), Decimal(0))
        out.append(OpcionPlan(n, cuota, round(p**n, 3), _usd(min(recup, deuda))))
    return tuple(out)


def mejor_accion(
    ev: Evaluacion,
    historial: Sequence[MesFamilia],
    acciones: Mapping[str, Mapping[str, Decimal]] = ACCIONES,
    meses_restantes: int = 5,
) -> Recomendacion:
    """Elige la acción preventiva de mayor valor esperado y, si hay deuda, el mejor plan de pago."""
    meses = sorted(historial, key=lambda m: m.mes)
    valor = meses[-1].valor_total
    p_np = Decimal(str(ev.prob_no_pago if ev.prob_no_pago is not None else ev.prob_mora))
    p_atiempo = 1 - Decimal(str(ev.prob_mora))
    valores: dict[str, Decimal] = {}
    for nombre, a in acciones.items():
        beneficio = valor * p_np * a["efecto"]
        costo = a["costo"]
        if nombre == "DESCUENTO_PRONTO_PAGO":
            # el descuento lo reciben todos los que pagan a tiempo (incluidos los que ya iban a pagar)
            costo += valor * DESCUENTO_PRONTO_PAGO * (p_atiempo + p_np * a["efecto"])
        valores[nombre] = _usd(beneficio - costo)
    if ev.nivel == NIVEL_VERDE:
        valores = {k: v for k, v in valores.items() if k in ("SIN_ACCION", "RECORDATORIO_WHATSAPP")}
    accion = max(valores, key=lambda k: (valores[k], k == "SIN_ACCION"))
    deuda = deuda_vencida(meses)
    planes = opciones_plan(deuda, valor, float(p_np), meses_restantes)
    plan = planes[0] if planes else None  # el más corto asequible: máxima recuperación esperada
    humano = ev.revision_humana or plan is not None
    if plan is not None:
        motivo = (
            f"Deuda vencida de USD {deuda}: plan de {plan.cuotas} cuotas de USD {plan.valor_cuota} "
            f"(P cumplir {plan.prob_cumplimiento:.0%}). Requiere aprobación de colecturía."
        )
    elif accion == "SIN_ACCION":
        motivo = "Riesgo bajo: ninguna acción preventiva compensa su costo."
    else:
        motivo = f"{accion} es la acción con mayor valor esperado (USD {valores[accion]} este mes)."
    return Recomendacion(
        accion=accion,
        valor_esperado_usd=valores[accion],
        alternativas=tuple(sorted(valores.items(), key=lambda kv: -kv[1])),
        plan_sugerido=plan,
        opciones_plan=planes,
        deuda_vencida_usd=deuda,
        requiere_aprobacion_humana=humano,
        motivo=motivo,
    )


@dataclass(frozen=True)
class RiesgoRetiro:
    nivel: str  # BAJO | MEDIO | ALTO
    puntos: int
    senales: tuple[str, ...]
    hijos: int
    valor_en_juego_usd: Decimal  # pensiones que se pierden si la familia se retira
    validado: bool = False


def riesgo_retiro(ev: Evaluacion, historial: Sequence[MesFamilia], meses_restantes: int) -> RiesgoRetiro:
    """Indicador HEURÍSTICO de que la familia no termine el año o no se re-matricule.

    No hay datos de retiros para entrenarlo ni validarlo: es un sistema de puntos con señales
    respaldadas por evidencia (investigacion.md): ~50 % de los retiros son por razones económicas
    (Mattilda 2025); con más de 3 meses de mora el colegio puede pedir el traslado al Distrito
    (Memorando MINEDUC-VGE-2022-00081-M). Debe validarse con los retiros reales del piloto.
    """
    meses = sorted(historial, key=lambda m: m.mes)
    vencidos = sum(m.vencido for m in meses)
    puntos, senales = 0, []
    if vencidos >= 3:
        puntos += 3
        senales.append(f"{vencidos} pensiones vencidas (umbral del Memorando VGE-2022-00081-M)")
    elif vencidos >= 1:
        puntos += 1
        senales.append(f"{vencidos} pensión(es) vencida(s)")
    if len(meses) >= 4 and sum(m.malo for m in meses[-2:]) == 2:
        puntos += 2
        senales.append("los dos últimos meses no pagó a tiempo")
    if any(m.abono_parcial for m in meses[-2:]):
        puntos += 1
        senales.append("abonos parciales recientes")
    if any(m.promesa_incumplida for m in meses):
        puntos += 1
        senales.append("promesa de pago incumplida")
    if ev.prob_no_pago is not None and ev.prob_no_pago >= 0.20:
        puntos += 1
        senales.append(f"probabilidad de no pago {ev.prob_no_pago:.0%}")
    nivel = "ALTO" if puntos >= 4 else "MEDIO" if puntos >= 2 else "BAJO"
    ult = meses[-1]
    en_juego = _usd(ult.valor_total * (meses_restantes + PENSIONES_POR_ANIO))
    return RiesgoRetiro(nivel, puntos, tuple(senales), ult.hijos, en_juego)


def como_dict(r: Recomendacion | RiesgoRetiro) -> dict[str, Any]:
    """Serializa a tipos JSON (Decimal → str) para la API o para guardar en el backend."""

    def conv(v: Any) -> Any:
        if isinstance(v, Decimal):
            return str(v)
        if isinstance(v, OpcionPlan):
            return {k: conv(x) for k, x in v.__dict__.items()}
        if isinstance(v, tuple):
            return [conv(x) for x in v]
        return v

    return {k: conv(v) for k, v in r.__dict__.items()}


__all__ = ["NIVEL_ROJO", "mejor_accion", "opciones_plan", "riesgo_retiro", "como_dict"]
