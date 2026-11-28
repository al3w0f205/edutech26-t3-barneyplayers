from uuid import UUID

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.security import Principal, require_roles
from app.repositories.store import Store
from app.schemas.receipts import ResolveInput
from app.services.receipts import receipt_view
from app.services.reconciliation import resolve_receipt

router = APIRouter(prefix="/review-queue", tags=["review"])


@router.get("")
async def queue(
    limit: int = 50,
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, object]]:
    receipts = await Store(session, principal.school_id).review_receipts(min(max(limit, 1), 100))
    return [receipt_view(receipt) for receipt in receipts]


@router.post("/{receipt_id}/resolve")
async def resolve(
    receipt_id: UUID,
    data: ResolveInput,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    state = await resolve_receipt(session, principal.school_id, receipt_id, data, str(principal.id))
    return {"receipt_id": str(receipt_id), "state": state}
