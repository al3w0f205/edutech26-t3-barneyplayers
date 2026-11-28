from datetime import date
from decimal import Decimal

from app.domain.risk import ChargeHistory, RiskRules, build_features, score_risk


def test_features_ignore_future_allocations_when_repository_filters_them() -> None:
    as_of = date(2026, 1, 31)
    unpaid = ChargeHistory(Decimal("185.00"), date(2026, 1, 10), ())
    features = build_features((unpaid,), as_of, None, 1)
    assert features.overdue_balance == Decimal("185.00")
    assert features.max_days_overdue == 21


def test_score_has_reasons_and_is_deterministic() -> None:
    rules = RiskRules(4, 40, 4, 24, 20, 2, 16, 35, 65)
    features = build_features(
        (ChargeHistory(Decimal("185.00"), date(2026, 1, 10), ()),),
        date(2026, 2, 20),
        None,
        1,
    )
    first = score_risk(features, rules)
    assert first == score_risk(features, rules)
    assert first.reasons
    assert 0 <= first.score <= 100
