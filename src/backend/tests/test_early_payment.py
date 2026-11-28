from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from hypothesis import given
from hypothesis import strategies as st

from app.domain.early_payment import (
    EarlyPaymentPolicy,
    EarlyPaymentQuote,
    early_payment_decision,
    format_early_payment_clause,
    next_due_charges,
    quote_early_payment,
)

POLICY = EarlyPaymentPolicy(
    enabled=True,
    discount_pct=Decimal("3.00"),
    days_before_due=5,
    concepts=("PENSION",),
    require_no_overdue=True,
    auto_reconcile=False,
)
DUE = date(2026, 2, 10)


def quote(
    as_of: date = date(2026, 2, 5),
    amount: str = "200.00",
    balance: str | None = None,
    concept: str = "PENSION",
    overdue: bool = False,
    policy: EarlyPaymentPolicy = POLICY,
) -> EarlyPaymentQuote:
    return quote_early_payment(
        Decimal(amount),
        Decimal(balance or amount),
        DUE,
        concept,
        as_of,
        overdue,
        policy,
    )


def test_eligible_quote_on_cutoff_day_inclusive() -> None:
    result = quote(as_of=date(2026, 2, 5))
    assert result.eligible and result.reason_code == "ELIGIBLE"
    assert result.discount_amount == Decimal("6.00")
    assert result.net_amount == Decimal("194.00")
    assert result.cutoff_date == date(2026, 2, 5)


def test_day_after_cutoff_is_rejected() -> None:
    result = quote(as_of=date(2026, 2, 6))
    assert not result.eligible and result.reason_code == "PAST_CUTOFF"
    assert result.net_amount == Decimal("200.00")


def test_half_up_rounding() -> None:
    result = quote(amount="133.33")
    assert result.discount_amount == Decimal("4.00")
    assert result.net_amount == Decimal("129.33")
    odd = quote(amount="150.50")  # 4.515 -> 4.52
    assert odd.discount_amount == Decimal("4.52")


def test_reason_codes_in_order() -> None:
    disabled = EarlyPaymentPolicy(False, Decimal("3"), 5, ("PENSION",), True, False)
    assert quote(policy=disabled).reason_code == "DISABLED"
    assert quote(concept="TRANSPORTE").reason_code == "CONCEPT_EXCLUDED"
    assert quote(balance="100.00").reason_code == "PARTIAL_CHARGE_NOT_ELIGIBLE"
    assert quote(overdue=True).reason_code == "HAS_OVERDUE_DEBT"
    lenient = EarlyPaymentPolicy(True, Decimal("3"), 5, ("PENSION",), False, False)
    assert quote(overdue=True, policy=lenient).eligible


@given(
    cents=st.integers(min_value=1, max_value=10_000_000),
    pct=st.decimals(min_value=0, max_value=50, places=2),
    offset=st.integers(min_value=-40, max_value=40),
)
def test_quote_invariants(cents: int, pct: Decimal, offset: int) -> None:
    amount = Decimal(cents) / Decimal(100)
    policy = EarlyPaymentPolicy(True, pct, 5, ("PENSION",), True, False)
    result = quote_early_payment(
        amount, amount, DUE, "PENSION", DUE + timedelta(days=offset), False, policy
    )
    assert result.discount_amount + result.net_amount == amount
    assert result.net_amount >= 0
    assert result.discount_amount == result.discount_amount.quantize(Decimal("0.01"))
    expected = pct > 0 and offset <= -5 and result.discount_amount > 0
    assert result.eligible == expected, result.reason_code


def test_decision_review_auto_and_fallbacks() -> None:
    charge_id = uuid4()
    quotes = {charge_id: quote(), uuid4(): quote(as_of=date(2026, 2, 9))}
    decision, chosen = early_payment_decision(Decimal("194.00"), quotes, 1, auto=False)
    assert decision is not None and decision.state == "NEEDS_REVIEW"
    assert decision.reasons == ("EARLY_PAYMENT_CANDIDATE",) and chosen == charge_id
    decision, chosen = early_payment_decision(Decimal("194.00"), quotes, 1, auto=True)
    assert decision is not None and decision.state == "MATCHED_AUTO" and chosen == charge_id
    assert early_payment_decision(Decimal("194.00"), quotes, 2, auto=True) == (None, None)
    assert early_payment_decision(Decimal("190.00"), quotes, 1, auto=True) == (None, None)
    # Dos cargos con el mismo neto: ambiguo, a revisión normal
    twins = {uuid4(): quote(), uuid4(): quote()}
    assert early_payment_decision(Decimal("194.00"), twins, 1, auto=True) == (None, None)


def test_clause_has_exact_amount_and_date() -> None:
    text = format_early_payment_clause(
        "2026-02", date(2026, 2, 5), Decimal("3.00"), Decimal("194.00"), Decimal("6.00")
    )
    assert "$194.00" in text and "05/02/2026" in text and "3 %" in text and "$6.00" in text


def test_only_next_charge_per_student_is_quoted() -> None:
    alice, bob = uuid4(), uuid4()
    march, april, may, bus, bob_april = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
    charges = [
        (march, alice, "PENSION", date(2026, 3, 10)),
        (april, alice, "PENSION", date(2026, 4, 10)),
        (may, alice, "PENSION", date(2026, 5, 10)),
        (bus, alice, "TRANSPORTE", date(2026, 2, 10)),
        (bob_april, bob, "PENSION", date(2026, 4, 10)),
    ]
    assert next_due_charges(charges, date(2026, 3, 1), ("PENSION",)) == {march, bob_april}
    # Pasado el vencimiento de marzo, el próximo es abril (marzo queda como mora)
    assert next_due_charges(charges, date(2026, 3, 11), ("PENSION",)) == {april, bob_april}
    assert quote_early_payment(
        Decimal("200"), Decimal("200"), DUE, "PENSION", date(2026, 2, 1), False, POLICY,
        is_next_charge=False,
    ).reason_code == "NOT_NEXT_CHARGE"  # fmt: skip


def test_discount_rounding_to_zero_is_not_eligible() -> None:
    tiny = EarlyPaymentPolicy(True, Decimal("0.01"), 5, ("PENSION",), True, False)
    result = quote(amount="40.00", policy=tiny)
    assert not result.eligible and result.reason_code == "DISCOUNT_TOO_SMALL"
