from fastapi import APIRouter, Depends, File, Header, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.security import Principal, require_roles
from app.core.time import today_guayaquil
from app.repositories.store import Store
from app.services.promises import update_family_promises
from app.services.reconciliation import reconcile_receipt
from app.services.statements import import_statement

router = APIRouter(prefix="/statements", tags=["statements"])


@router.get("")
async def list_statements(
    principal: Principal = Depends(require_roles("COLECTURIA", "DIRECCION", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, str | None]]:
    statements = await Store(session, principal.school_id).statements()
    return [
        {
            "id": str(statement.id),
            "bank": statement.bank,
            "date_from": statement.date_from.isoformat() if statement.date_from else None,
            "date_to": statement.date_to.isoformat() if statement.date_to else None,
            "created_at": statement.created_at.isoformat(),
            "parser_name": statement.parser_name,
            "parser_version": statement.parser_version,
        }
        for statement in statements
    ]


@router.post("")
async def post_statement(
    file: UploadFile = File(),
    idempotency_key: str = Header(alias="Idempotency-Key"),
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    result = await import_statement(
        session,
        principal.school_id,
        await file.read(10_485_761),
        str(principal.id),
        idempotency_key,
    )
    pending = await Store(session, principal.school_id).pending_receipts()
    pending_ids = [(receipt.id, receipt.family_id) for receipt in pending]
    await session.rollback()
    for receipt_id, family_id in pending_ids:
        state = await reconcile_receipt(session, principal.school_id, receipt_id)
        if state == "MATCHED":
            await update_family_promises(session, principal.school_id, family_id, today_guayaquil())
    return result
