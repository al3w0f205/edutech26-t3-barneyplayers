"""Descuento por pronto pago (ProntoPago): reglas puras, sin I/O.

El descuento nunca modifica el cargo: se registra como un ajuste aparte (nota de crédito
interna). La fecha que decide la elegibilidad es la del movimiento bancario, nunca la que
declara el comprobante.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from app.domain.reconciliation import MatchDecision

CENT = Decimal("0.01")
ADJUSTMENT_KIND = "EARLY_PAYMENT_DISCOUNT"


@dataclass(frozen=True)
class EarlyPaymentPolicy:
    enabled: bool
    discount_pct: Decimal
    days_before_due: int
    concepts: tuple[str, ...]
    require_no_overdue: bool
    auto_reconcile: bool


@dataclass(frozen=True)
class EarlyPaymentQuote:
    eligible: bool
    reason_code: str
    original_amount: Decimal
    discount_pct: Decimal
    discount_amount: Decimal
    net_amount: Decimal
    cutoff_date: date


def cutoff_for(due_date: date, policy: EarlyPaymentPolicy) -> date:
    """Último día (inclusive) en que el pago todavía recibe el descuento."""
    return due_date - timedelta(days=policy.days_before_due)


def discount_for(balance: Decimal, pct: Decimal) -> Decimal:
    return (balance * pct / Decimal(100)).quantize(CENT, rounding=ROUND_HALF_UP)


def quote_early_payment(
    charge_amount: Decimal,
    open_balance: Decimal,
    due_date: date,
    concept: str,
    as_of: date,
    has_overdue_debt: bool,
    policy: EarlyPaymentPolicy,
    is_next_charge: bool = True,
) -> EarlyPaymentQuote:
    cutoff = cutoff_for(due_date, policy)

    def rejected(code: str) -> EarlyPaymentQuote:
        return EarlyPaymentQuote(
            False, code, open_balance, policy.discount_pct, Decimal("0.00"), open_balance, cutoff
        )

    if not policy.enabled or policy.discount_pct <= 0:
        return rejected("DISABLED")
    if concept not in policy.concepts:
        return rejected("CONCEPT_EXCLUDED")
    if not is_next_charge:
        # Solo el próximo vencimiento del estudiante: no se adelantan meses futuros.
        return rejected("NOT_NEXT_CHARGE")
    if open_balance != charge_amount or open_balance <= 0:
        return rejected("PARTIAL_CHARGE_NOT_ELIGIBLE")
    if policy.require_no_overdue and has_overdue_debt:
        return rejected("HAS_OVERDUE_DEBT")
    if as_of > cutoff:
        return rejected("PAST_CUTOFF")
    discount = discount_for(open_balance, policy.discount_pct)
    if discount <= 0:
        return rejected("DISCOUNT_TOO_SMALL")
    return EarlyPaymentQuote(
        True,
        "ELIGIBLE",
        open_balance,
        policy.discount_pct,
        discount,
        open_balance - discount,
        cutoff,
    )


def next_due_charges(
    charges: Iterable[tuple[UUID, UUID, str, date]],
    as_of: date,
    concepts: tuple[str, ...],
) -> set[UUID]:
    """Por estudiante, el cargo de un rubro con descuento que vence primero desde `as_of`.

    `charges` = (charge_id, student_id, concept, due_date) de los cargos abiertos.
    """
    items = list(charges)
    first: dict[UUID, date] = {}
    for _, student_id, concept, due_date in items:
        if concept in concepts and due_date >= as_of:
            current = first.get(student_id)
            if current is None or due_date < current:
                first[student_id] = due_date
    return {
        charge_id
        for charge_id, student_id, concept, due_date in items
        if concept in concepts and first.get(student_id) == due_date
    }


def early_payment_decision(
    movement_amount: Decimal,
    quotes: Mapping[UUID, EarlyPaymentQuote],
    student_count: int,
    auto: bool,
) -> tuple[MatchDecision | None, UUID | None]:
    """Si el movimiento paga exactamente el neto con descuento de un único cargo elegible.

    Multi-hermano o montos que no cuadran siguen el flujo normal (revisión humana).
    """
    if student_count != 1:
        return None, None
    matches = [
        charge_id
        for charge_id, quote in quotes.items()
        if quote.eligible and quote.net_amount == movement_amount
    ]
    if len(matches) != 1:
        return None, None
    if auto:
        return MatchDecision("MATCHED_AUTO", ("EARLY_PAYMENT_APPLIED",)), matches[0]
    return MatchDecision("NEEDS_REVIEW", ("EARLY_PAYMENT_CANDIDATE",)), matches[0]


def format_early_payment_clause(
    period: str,
    cutoff_date: date,
    discount_pct: Decimal,
    net_amount: Decimal,
    discount_amount: Decimal,
) -> str:
    pct = discount_pct.normalize()
    return (
        f"Descuento por pronto pago: si transfiere hasta el {cutoff_date:%d/%m/%Y}, "
        f"paga ${net_amount:.2f} por la pensión {period} "
        f"({pct:f} % de descuento, ahorra ${discount_amount:.2f})."
    )
