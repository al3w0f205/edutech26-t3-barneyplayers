from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True)
class PlanRules:
    max_installments: int
    min_down_payment_pct: Decimal
    due_day: int


@dataclass(frozen=True)
class ProposedInstallment:
    due_date: date
    amount: Decimal


@dataclass(frozen=True)
class PlanOption:
    installments: tuple[ProposedInstallment, ...]
    total: Decimal


def add_months(day: date, months: int, due_day: int) -> date:
    month_index = day.year * 12 + day.month - 1 + months
    year, month_zero = divmod(month_index, 12)
    month = month_zero + 1
    return date(year, month, min(due_day, monthrange(year, month)[1]))


def simulate_plans(balance: Decimal, today: date, rules: PlanRules) -> tuple[PlanOption, ...]:
    if balance <= 0 or rules.max_installments < 2:
        return ()
    counts = sorted(
        {count for count in (2, 3, rules.max_installments) if 2 <= count <= rules.max_installments}
    )
    down = (balance * rules.min_down_payment_pct / Decimal(100)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    down = max(Decimal("0.01"), min(balance, down))
    options: list[PlanOption] = []
    for count in counts:
        if balance - down < Decimal("0.01") * (count - 1):
            continue
        remainder = balance - down
        regular = (remainder / Decimal(count - 1)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        installments = [ProposedInstallment(today, down)]
        for index in range(1, count):
            amount = remainder - regular * (count - 2) if index == count - 1 else regular
            installments.append(
                ProposedInstallment(add_months(today, index, rules.due_day), amount)
            )
        options.append(PlanOption(tuple(installments), balance))
    return tuple(options)


@dataclass(frozen=True)
class MlPlanShape:
    """Estructura que propone el ML: cuántas cuotas y en qué fechas. Los montos los fija el
    backend con su propio saldo (la IA/ML nunca decide dinero)."""

    due_dates: tuple[date, ...]
    plan_type: str
    pattern: str
    description: str
    rationale: str


def ml_plan_shape(action: dict[str, object], today: date, rules: PlanRules) -> MlPlanShape | None:
    """Extrae del resultado de /accion las fechas de las cuotas de la deuda.

    1. Si el plan recomendado es una regularización, usa sus cuotas de deuda.
    2. Si no, usa la opción más corta de `mejor_accion.opciones_plan` en los próximos meses.
    """
    plan = action.get("plan_recomendado")
    best = action.get("mejor_accion")
    if not isinstance(plan, dict):
        return None
    dates: list[date] = []
    calendar = plan.get("calendario")
    if isinstance(calendar, list):
        for item in calendar:
            if isinstance(item, dict) and "de la deuda" in str(item.get("concepto", "")):
                try:
                    dates.append(date.fromisoformat(str(item["fecha"])))
                except (KeyError, ValueError):
                    return None
    plan_type = str(plan.get("tipo", ""))
    description = str(plan.get("descripcion", ""))
    rationale = str(plan.get("justificacion", ""))
    if not dates and isinstance(best, dict):
        options = best.get("opciones_plan")
        if isinstance(options, list) and options and isinstance(options[0], dict):
            count = options[0].get("cuotas")
            if type(count) is int and count > 0:
                dates = [add_months(today, index, rules.due_day) for index in range(1, count + 1)]
                # El patrón del mes no es de regularización: la deuda va en cuotas aparte.
                pattern_note = f" Su forma de pagar: {description}" if description else ""
                plan_type = "CUOTAS_DEUDA"
                description = (
                    f"La deuda vencida en {count} cuota(s) junto a la pensión del mes, "
                    "sin superar una pensión extra por mes." + pattern_note
                )
    dates = sorted({max(day, today) for day in dates})[: max(1, rules.max_installments)]
    if not dates:
        return None
    return MlPlanShape(tuple(dates), plan_type, str(plan.get("patron", "")), description, rationale)


def split_amount(total: Decimal, dates: tuple[date, ...]) -> tuple[ProposedInstallment, ...]:
    """Reparte `total` en cuotas iguales; la última absorbe el redondeo (suma exacta)."""
    if total <= 0 or not dates:
        return ()
    count = len(dates)
    regular = (total / Decimal(count)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    parts = [ProposedInstallment(day, regular) for day in dates[:-1]]
    parts.append(ProposedInstallment(dates[-1], total - regular * (count - 1)))
    if any(part.amount <= 0 for part in parts):
        return (ProposedInstallment(dates[-1], total),)
    return tuple(parts)


def cover_charges(
    total: Decimal, open_charges: list[tuple[str, Decimal]]
) -> list[tuple[str, Decimal]]:
    """Qué cargos cubre un plan: del más antiguo al más reciente hasta completar `total`."""
    covered: list[tuple[str, Decimal]] = []
    remaining = total
    for charge_id, balance in open_charges:
        if remaining <= 0:
            break
        take = min(balance, remaining)
        if take > 0:
            covered.append((charge_id, take))
            remaining -= take
    return covered


@dataclass(frozen=True)
class PlanProgress:
    paid: Decimal
    pending: Decimal
    installment_pending: tuple[Decimal, ...]


def plan_progress(
    covered: list[tuple[str, Decimal]],
    balances: dict[str, Decimal],
    installments: tuple[Decimal, ...],
) -> PlanProgress:
    """Cuánto del plan ya se pagó según el saldo actual de los cargos que cubre.

    Lo pagado se descuenta de las cuotas en orden. Un cargo sin saldo no figura en `balances`.
    """
    zero = Decimal("0.00")
    pending = sum(
        (min(amount, max(zero, balances.get(charge, zero))) for charge, amount in covered), zero
    )
    paid = sum((amount for _, amount in covered), zero) - pending
    remaining = paid
    left: list[Decimal] = []
    for amount in installments:
        applied = min(amount, remaining)
        remaining -= applied
        left.append(amount - applied)
    return PlanProgress(paid, pending, tuple(left))
