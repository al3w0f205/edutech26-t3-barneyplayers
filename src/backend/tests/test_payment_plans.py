from datetime import date
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from app.domain.payment_plans import PlanRules, simulate_plans


@given(st.decimals(min_value="1.00", max_value="999999.99", places=2))
def test_installments_sum_exactly(balance: Decimal) -> None:
    rules = PlanRules(max_installments=6, min_down_payment_pct=Decimal("10.00"), due_day=10)
    options = simulate_plans(balance, date(2026, 11, 27), rules)
    assert options
    for option in options:
        assert sum((part.amount for part in option.installments), Decimal("0.00")) == balance
        assert all(part.amount > 0 for part in option.installments)
        assert len(option.installments) <= rules.max_installments


def test_no_plan_for_zero_balance() -> None:
    rules = PlanRules(6, Decimal("10.00"), 10)
    assert simulate_plans(Decimal("0.00"), date(2026, 11, 27), rules) == ()
