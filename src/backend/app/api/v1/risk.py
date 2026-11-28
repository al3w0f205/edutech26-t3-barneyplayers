from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.security import Principal, current_principal, require_family, require_roles
from app.core.time import today_guayaquil
from app.repositories.store import Store
from app.services.risk import assess_family, school_predictions

router = APIRouter(tags=["risk"])


class RecomputeInput(BaseModel):
    as_of: date | None = None


@router.get("/risk/top")
async def top_risk(
    limit: int = 20,
    principal: Principal = Depends(require_roles("COLECTURIA", "DIRECCION", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, str | int]]:
    assessments = await Store(session, principal.school_id).top_risk(min(max(limit, 1), 100))
    return [
        {
            "family_id": str(item.family_id),
            "score": item.score,
            "traffic_light": item.traffic_light,
            "calculated_at": item.calculated_at.isoformat(),
        }
        for item in assessments
    ]


@router.get("/families/{family_id}/risk")
async def family_risk(
    family_id: UUID,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, object]]:
    require_family(principal, family_id)
    assessments = await Store(session, principal.school_id).risk_history(family_id)
    return [
        {
            "id": str(item.id),
            "score": item.score,
            "traffic_light": item.traffic_light,
            "reasons": item.reasons,
            "features": item.features,
            "calculated_at": item.calculated_at.isoformat(),
        }
        for item in assessments
    ]


@router.post("/risk/recompute")
async def recompute(
    data: RecomputeInput,
    principal: Principal = Depends(require_roles("ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, int]:
    family_ids = await Store(session, principal.school_id).family_ids()
    await session.rollback()
    as_of = data.as_of or today_guayaquil()
    predictions = await school_predictions(session, principal.school_id, as_of)
    for family_id in family_ids:
        await assess_family(session, principal.school_id, family_id, as_of, predictions)
    return {"recomputed": len(family_ids)}
