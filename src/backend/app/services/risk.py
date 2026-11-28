import json
from datetime import date
from pathlib import Path
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.time import today_guayaquil
from app.domain.risk import RiskRules, build_features, score_risk
from app.models.tables import RiskAssessment
from app.repositories.store import Store


def load_rules() -> tuple[str, RiskRules]:
    path = Path(__file__).resolve().parents[1] / "core" / "risk_rules.json"
    config = json.loads(path.read_text(encoding="utf-8"))
    version = str(config.pop("model_version"))
    return version, RiskRules(**config)


async def assess_family(
    session: AsyncSession, school_id: UUID, family_id: UUID, as_of: date
) -> RiskAssessment:
    if as_of > today_guayaquil():
        raise AppError(400, "FUTURE_DATE_INVALID", "La fecha de corte no puede ser futura")
    store = Store(session, school_id)
    async with session.begin():
        if await store.family(family_id) is None:
            raise AppError(404, "FAMILY_NOT_FOUND", "Familia no encontrada")
        previous = await store.latest_risk(family_id)
        histories, last_payment, student_count = await store.risk_inputs(family_id, as_of)
        features = build_features(histories, as_of, last_payment, student_count)
        version, rules = load_rules()
        result = score_risk(features, rules)
        assessment = RiskAssessment(
            school_id=school_id,
            family_id=family_id,
            score=result.score,
            traffic_light=result.traffic_light,
            model_version=version,
            features={
                "overdue_balance": str(features.overdue_balance),
                "max_days_overdue": features.max_days_overdue,
                "late_payment_ratio": str(features.late_payment_ratio),
                "months_since_last_payment": features.months_since_last_payment,
                "student_count": features.student_count,
                "as_of": as_of.isoformat(),
            },
            reasons=list(result.reasons),
        )
        store.add(assessment)
        await store.flush()
        store.audit("risk_assessment", assessment.id, "created", "system")
        levels = {"VERDE": 0, "AMARILLO": 1, "ROJO": 2}
        if previous and levels[result.traffic_light] > levels[previous.traffic_light]:
            store.event("risk.alert", {"school_id": str(school_id), "family_id": str(family_id)})
        return assessment
