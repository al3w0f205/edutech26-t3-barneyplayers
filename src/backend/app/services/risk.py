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
from app.services import ml


def load_rules() -> tuple[str, RiskRules]:
    path = Path(__file__).resolve().parents[1] / "core" / "risk_rules.json"
    config = json.loads(path.read_text(encoding="utf-8"))
    version = str(config.pop("model_version"))
    return version, RiskRules(**config)


async def assess_family(
    session: AsyncSession,
    school_id: UUID,
    family_id: UUID,
    as_of: date,
    prediction: dict[str, object] | None = None,
    *,
    use_ml: bool = True,
) -> RiskAssessment:
    """Guarda una evaluación de riesgo. Usa el ML (historial de la BD) y, si no responde,
    las reglas propias. `prediction` permite reutilizar un cálculo de todo el colegio."""
    if as_of > today_guayaquil():
        raise AppError(400, "FUTURE_DATE_INVALID", "La fecha de corte no puede ser futura")
    store = Store(session, school_id)
    if prediction is None and use_ml and ml.enabled():
        family_row = await store.family(family_id)
        if family_row is not None:
            prediction = (await ml.school_scores(session, school_id, as_of)).get(family_row.code)
        await session.rollback()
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
        checked = ml.valid_prediction(prediction)
        if checked is not None:
            score, level, ml_version, factors = checked
            version = f"ml:{ml_version}"
            reasons = [
                {"source": "ml", **factor} if isinstance(factor, dict) else {"source": "ml"}
                for factor in factors
            ] or [{"source": "ml"}]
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


async def recompute_school(session: AsyncSession, school_id: UUID, as_of: date) -> dict[str, int]:
    """Recalcula todas las familias con una sola llamada al ML (o reglas si no responde)."""
    store = Store(session, school_id)
    families = await store.families_with_codes()
    scores = await ml.school_scores(session, school_id, as_of)
    await session.rollback()
    with_ml = 0
    for family_id, code in families:
        prediction = scores.get(code)
        if ml.valid_prediction(prediction):
            with_ml += 1
        await assess_family(session, school_id, family_id, as_of, prediction, use_ml=False)
    return {"recomputed": len(families), "with_ml": with_ml}
