from datetime import date
from decimal import Decimal


def promise_decision(amount: Decimal, paid: Decimal, due_date: date, as_of: date) -> str:
    if paid >= amount:
        return "CUMPLIDA"
    if as_of > due_date:
        return "INCUMPLIDA"
    return "PENDING"
