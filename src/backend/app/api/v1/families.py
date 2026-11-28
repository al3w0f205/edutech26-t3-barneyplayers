from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal, current_principal, require_family
from app.repositories.store import Store

router = APIRouter(prefix="/families", tags=["families"])


@router.get("/{family_id}/balance")
async def balance(
    family_id: UUID,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    require_family(principal, family_id)
    store = Store(session, principal.school_id)
    if await store.family(family_id) is None:
        raise AppError(404, "FAMILY_NOT_FOUND", "Familia no encontrada")
    total, overdue = await store.family_balance(family_id)
    return {"family_id": str(family_id), "balance": str(total), "overdue_balance": str(overdue)}


@router.get("/{family_id}/charges")
async def charges(
    family_id: UUID,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, str]]:
    require_family(principal, family_id)
    store = Store(session, principal.school_id)
    if await store.family(family_id) is None:
        raise AppError(404, "FAMILY_NOT_FOUND", "Familia no encontrada")
    open_charges = await store.open_charges(family_id)
    return [
        {
            "id": str(charge.id),
            "student_id": str(charge.student_id),
            "concept": charge.concept,
            "period": charge.period,
            "due_date": charge.due_date.isoformat(),
            "amount": str(charge.amount),
            "balance": str(remaining),
        }
        for charge, remaining in open_charges
    ]
