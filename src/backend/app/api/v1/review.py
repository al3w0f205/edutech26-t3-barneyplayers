from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal, require_roles
from app.core.time import today_guayaquil
from app.repositories.review_worklist import worklist
from app.repositories.store import Store
from app.schemas.receipts import ResolveInput
from app.services.promises import update_family_promises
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


@router.get("/worklist")
async def prioritized_queue(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, object]]:
    return await worklist(session, principal.school_id, limit, offset)


@router.get("/{receipt_id}")
async def review_detail(
    receipt_id: UUID,
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    store = Store(session, principal.school_id)
    receipt = await store.receipt(receipt_id)
    if receipt is None or receipt.state != "NEEDS_REVIEW":
        raise AppError(404, "REVIEW_NOT_FOUND", "Caso de revisión no encontrado")
    extraction = await store.latest_extraction(receipt_id)
    match = await store.match(receipt_id)
    fields = extraction.fields if extraction else {}
    candidates = (
        await store.movements_for_reference(fields["bank"], fields["reference"])
        if fields.get("bank") and fields.get("reference")
        else []
    )
    return {
        "receipt": receipt_view(receipt),
        "extraction": fields,
        "detector": next(
            (
                event.payload
                for event in reversed(await store.history(receipt_id))
                if event.action == "detector_evaluated"
            ),
            None,
        ),
        "reasons": match.reasons if match else [],
        "candidate_movements": [
            {
                "id": str(movement.id),
                "bank": movement.bank,
                "reference": movement.reference,
                "date": movement.date.isoformat(),
                "amount": str(movement.amount),
                "sender": movement.sender,
            }
            for movement in candidates
        ],
    }


@router.post("/{receipt_id}/resolve")
async def resolve(
    receipt_id: UUID,
    data: ResolveInput,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    state = await resolve_receipt(
        session, principal.school_id, receipt_id, data, str(principal.id), idempotency_key
    )
    if state == "MATCHED":
        receipt = await Store(session, principal.school_id).receipt(receipt_id)
        if receipt is not None:
            family_id = receipt.family_id
            await session.rollback()
            await update_family_promises(session, principal.school_id, family_id, today_guayaquil())
    return {"receipt_id": str(receipt_id), "state": state}
