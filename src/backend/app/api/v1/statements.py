from fastapi import APIRouter, Depends, File, Header, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.security import Principal, require_roles
from app.repositories.store import Store
from app.services.reconciliation import reconcile_receipt
from app.services.statements import import_statement

router = APIRouter(prefix="/statements", tags=["statements"])


@router.post("")
async def post_statement(
    file: UploadFile = File(),
    idempotency_key: str = Header(alias="Idempotency-Key"),
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    result = await import_statement(
        session, principal.school_id, await file.read(), str(principal.id)
    )
    pending = await Store(session, principal.school_id).pending_receipts()
    pending_ids = [receipt.id for receipt in pending]
    await session.rollback()
    for receipt_id in pending_ids:
        await reconcile_receipt(session, principal.school_id, receipt_id)
    return result
