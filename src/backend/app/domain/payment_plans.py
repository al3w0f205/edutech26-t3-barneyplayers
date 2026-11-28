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
