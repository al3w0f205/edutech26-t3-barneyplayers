import json
from datetime import date
from pathlib import Path
from urllib.parse import quote
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.scoring import scoring_request
from app.core.config import get_settings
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
        await store.lock("risk", str(family_id))
        family = await store.family(family_id)
        if family is None:
            raise AppError(404, "FAMILY_NOT_FOUND", "Familia no encontrada")
        previous = await store.latest_risk(family_id)
        histories, last_payment, student_count = await store.risk_inputs(family_id, as_of)
        features = build_features(histories, as_of, last_payment, student_count)
        version, rules = load_rules()
        result = score_risk(features, rules)
        score, level, reasons = result.score, result.traffic_light, list(result.reasons)
        settings = get_settings()
        if settings.scoring_url and str(school_id) == settings.scoring_demo_school_id:
            try:
                prediction = await scoring_request("GET", f"/scores/{quote(family.code, safe='')}")
            except AppError:
                prediction = None
            if isinstance(prediction, dict):
                candidate = prediction.get("score")
                candidate_level = prediction.get("nivel")
                candidate_version = prediction.get("modelo_version")
                if (
                    type(candidate) is int
                    and 0 <= candidate <= 100
                    and candidate_level in ("VERDE", "AMARILLO", "ROJO")
                    and isinstance(candidate_version, str)
                    and 0 < len(candidate_version) <= 45
                ):
                    score, level, version = candidate, candidate_level, f"demo:{candidate_version}"
                    reasons = [{"source": "scoring_demo"}]
        assessment = RiskAssessment(
            school_id=school_id,
            family_id=family_id,
            score=score,
            traffic_light=level,
            model_version=version,
            features={
                "overdue_balance": str(features.overdue_balance),
                "max_days_overdue": features.max_days_overdue,
                "late_payment_ratio": str(features.late_payment_ratio),
                "months_since_last_payment": features.months_since_last_payment,
                "student_count": features.student_count,
                "as_of": as_of.isoformat(),
            },
            reasons=reasons,
        )
        store.add(assessment)
        await store.flush()
        store.audit("risk_assessment", assessment.id, "created", "system")
        levels = {"VERDE": 0, "AMARILLO": 1, "ROJO": 2}
        if previous and levels[level] > levels[previous.traffic_light]:
            store.event("risk.alert", {"school_id": str(school_id), "family_id": str(family_id)})
        return assessment
