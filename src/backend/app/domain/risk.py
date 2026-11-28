from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class ChargeHistory:
    amount: Decimal
    due_date: date
    allocations: tuple[tuple[Decimal, date], ...]


@dataclass(frozen=True)
class RiskFeatures:
    overdue_balance: Decimal
    max_days_overdue: int
    late_payment_ratio: Decimal
    months_since_last_payment: int
    student_count: int


@dataclass(frozen=True)
class RiskRules:
    overdue_per_100_points: int
    max_overdue_points: int
    days_per_30_points: int
    max_days_points: int
    late_ratio_points: int
    month_without_payment_points: int
    max_no_payment_points: int
    yellow_threshold: int
    red_threshold: int


@dataclass(frozen=True)
class RiskResult:
    score: int
    traffic_light: str
    reasons: tuple[dict[str, str | int], ...]


def build_features(
    histories: tuple[ChargeHistory, ...],
    as_of: date,
    last_payment: date | None,
    student_count: int,
) -> RiskFeatures:
    overdue = Decimal("0.00")
    max_days = 0
    late = 0
    paid = 0
    for history in histories:
        allocated = sum((amount for amount, _ in history.allocations), Decimal("0.00"))
        balance = max(Decimal("0.00"), history.amount - allocated)
        if history.due_date < as_of and balance > 0:
            overdue += balance
            max_days = max(max_days, (as_of - history.due_date).days)
        for _, payment_date in history.allocations:
            paid += 1
            late += int(payment_date > history.due_date)
    ratio = Decimal(late) / Decimal(paid) if paid else Decimal("0")
    months = (
        max(0, (as_of.year - last_payment.year) * 12 + as_of.month - last_payment.month)
        if last_payment
        else 12
    )
    return RiskFeatures(overdue, max_days, ratio, months, student_count)


def score_risk(features: RiskFeatures, rules: RiskRules) -> RiskResult:
    contributions = (
        (
            "OVERDUE_BALANCE",
            min(
                rules.max_overdue_points,
                int(features.overdue_balance // Decimal("100")) * rules.overdue_per_100_points,
            ),
        ),
        (
            "DAYS_OVERDUE",
            min(
                rules.max_days_points, (features.max_days_overdue // 30) * rules.days_per_30_points
            ),
        ),
        ("LATE_PAYMENTS", int(features.late_payment_ratio * rules.late_ratio_points)),
        (
            "NO_RECENT_PAYMENT",
            min(
                rules.max_no_payment_points,
                features.months_since_last_payment * rules.month_without_payment_points,
            ),
        ),
    )
    score = min(100, sum(points for _, points in contributions))
    light = (
        "ROJO"
        if score >= rules.red_threshold
        else "AMARILLO"
        if score >= rules.yellow_threshold
        else "VERDE"
    )
    reasons: tuple[dict[str, str | int], ...] = tuple(
        {"code": code, "contribution": points} for code, points in contributions if points > 0
    )
    return RiskResult(score, light, reasons)
