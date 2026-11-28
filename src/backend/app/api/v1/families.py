from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal, current_principal, require_family, require_roles
from app.repositories.store import Store

router = APIRouter(prefix="/families", tags=["families"])


@router.get("")
async def list_families(
    search: str = "",
    limit: int = 50,
    principal: Principal = Depends(require_roles("COLECTURIA", "DIRECCION", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, str]]:
    families = await Store(session, principal.school_id).list_families(
        search[:30], min(max(limit, 1), 100)
    )
    return [{"id": str(family_id), "code": code} for family_id, code in families]


@router.get("/lookup")
async def lookup_families(
    q: str = Query(min_length=2, max_length=40),
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, Any]]:
    """Para cargar un comprobante: busca por REP-, EST- o nombre del representante o estudiante."""
    return await Store(session, principal.school_id).lookup_families(q.strip(), 10)


@router.get("/{family_id}/students")
async def family_students(
    family_id: UUID,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, str]]:
    require_family(principal, family_id)
    students = await Store(session, principal.school_id).family_students(family_id)
    return [{"id": str(student_id), "code": code} for student_id, code in students]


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
