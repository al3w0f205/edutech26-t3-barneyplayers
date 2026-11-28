from datetime import date as Date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.security import Principal, current_principal, require_family
from app.repositories.store import Store
from app.services.promises import create_promise

router = APIRouter(prefix="/promises", tags=["promises"])


class PromiseInput(BaseModel):
    family_id: UUID
    due_date: Date
    amount: Decimal = Field(gt=0)


@router.post("")
async def post_promise(
    data: PromiseInput,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    require_family(principal, data.family_id)
    promise = await create_promise(
        session,
        principal.school_id,
        data.family_id,
        data.due_date,
        data.amount,
        str(principal.id),
        idempotency_key,
    )
    return {"id": str(promise.id), "state": promise.state, "amount": str(promise.amount)}


@router.get("")
async def list_promises(
    family_id: UUID,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, str]]:
    require_family(principal, family_id)
    promises = await Store(session, principal.school_id).promises(family_id)
    return [
        {
            "id": str(promise.id),
            "due_date": promise.due_date.isoformat(),
            "amount": str(promise.amount),
            "state": promise.state,
        }
        for promise in promises
    ]
