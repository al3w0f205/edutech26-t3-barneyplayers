from datetime import date
from decimal import Decimal

from app.domain.promises import promise_decision


def test_promise_states() -> None:
    due = date(2026, 11, 28)
    amount = Decimal("185.00")
    assert promise_decision(amount, Decimal("0.00"), due, due) == "PENDING"
    assert promise_decision(amount, Decimal("184.99"), due, date(2026, 11, 29)) == "INCUMPLIDA"
    assert promise_decision(amount, amount, due, date(2026, 11, 29)) == "CUMPLIDA"
