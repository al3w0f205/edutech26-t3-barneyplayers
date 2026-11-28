from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, UploadFile
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import (
    Principal,
    current_principal,
    require_family,
    service_principal,
)
from app.repositories.store import Store
from app.schemas.receipts import ExtractionInput
from app.services.receipts import receipt_view, save_extraction, submit_receipt
from app.services.reconciliation import reconcile_receipt

router = APIRouter(prefix="/receipts", tags=["receipts"])


@router.post("")
async def upload_receipt(
    file: UploadFile = File(),
    family_id: UUID = Form(),
    student_codes: str = Form(),
    idempotency_key: str = Header(alias="Idempotency-Key"),
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    require_family(principal, family_id)
    if principal.role not in ("GUARDIAN", "COLECTURIA", "ADMIN"):
        raise AppError(403, "FORBIDDEN", "No puede subir comprobantes")
    receipt = await submit_receipt(
        session,
        principal.school_id,
        family_id,
        [part.strip() for part in student_codes.split(",") if part.strip()],
        await file.read(),
        "web",
        str(principal.id),
    )
    return receipt_view(receipt)


@router.get("/{receipt_id}")
async def get_receipt(
    receipt_id: UUID,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    receipt = await Store(session, principal.school_id).receipt(receipt_id)
    if receipt is None:
        raise AppError(404, "RECEIPT_NOT_FOUND", "Comprobante no encontrado")
    require_family(principal, receipt.family_id)
    return receipt_view(receipt)


@router.get("/{receipt_id}/history")
async def receipt_history(
    receipt_id: UUID,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, str | None]]:
    receipt = await Store(session, principal.school_id).receipt(receipt_id)
    if receipt is None:
        raise AppError(404, "RECEIPT_NOT_FOUND", "Comprobante no encontrado")
    require_family(principal, receipt.family_id)
    events = await Store(session, principal.school_id).history(receipt_id)
    return [
        {
            "action": event.action,
            "old_state": event.old_state,
            "new_state": event.new_state,
            "at": event.created_at.isoformat(),
        }
        for event in events
    ]


@router.get("/{receipt_id}/file")
async def download_for_ocr(
    receipt_id: UUID,
    principal: Principal = Depends(service_principal),
    session: AsyncSession = Depends(get_session),
) -> Response:
    receipt = await Store(session, principal.school_id).receipt(receipt_id)
    if receipt is None:
        raise AppError(404, "RECEIPT_NOT_FOUND", "Comprobante no encontrado")
    return Response(Path(receipt.file_path).read_bytes(), media_type=receipt.mime_type)


@router.post("/{receipt_id}/extraction")
async def post_extraction(
    receipt_id: UUID,
    data: ExtractionInput,
    principal: Principal = Depends(service_principal),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    receipt = await save_extraction(session, principal.school_id, receipt_id, data)
    if receipt.state == "EXTRACTED":
        state = await reconcile_receipt(session, principal.school_id, receipt_id)
    else:
        state = receipt.state
    return {"receipt_id": str(receipt_id), "state": state}
