from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, UploadFile
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import (
    Principal,
    current_principal,
    require_family,
    require_roles,
    service_principal,
)
from app.core.time import today_guayaquil
from app.repositories.store import Store
from app.schemas.receipts import ExtractionInput
from app.services.payment_confirmation import confirmation
from app.services.promises import update_family_promises
from app.services.receipts import receipt_view, retry_ocr, save_extraction, submit_receipt
from app.services.reconciliation import reconcile_receipt

router = APIRouter(prefix="/receipts", tags=["receipts"])


def file_response(path_string: str, mime_type: str) -> Response:
    path = Path(path_string)
    if not path.is_file():
        raise AppError(410, "FILE_EXPIRED", "El archivo ya no está disponible")
    return Response(path.read_bytes(), media_type=mime_type)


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
        await file.read(get_settings().max_upload_bytes + 1),
        "web",
        str(principal.id),
        idempotency_key,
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


@router.get("/{receipt_id}/analysis")
async def receipt_analysis(
    receipt_id: UUID,
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Lo que leyó el OCR, el puntaje del detector y la decisión, en cualquier estado."""
    store = Store(session, principal.school_id)
    receipt = await store.receipt(receipt_id)
    if receipt is None:
        raise AppError(404, "RECEIPT_NOT_FOUND", "Comprobante no encontrado")
    extraction = await store.latest_extraction(receipt_id)
    match = await store.match(receipt_id)
    fields = dict(extraction.fields) if extraction else {}
    for internal in ("tokens", "latency_ms", "prompt_version", "model"):
        fields.pop(internal, None)
    return {
        "receipt": receipt_view(receipt),
        "extraction": fields,
        "confidence": str(extraction.confidence) if extraction else None,
        "fraud_score": receipt.fraud_score,
        "fraud_reasons": receipt.fraud_reasons or [],
        "reasons": match.reasons if match else [],
    }


@router.post("/{receipt_id}/retry-ocr")
async def retry_receipt_ocr(
    receipt_id: UUID,
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Relee con la IA un comprobante que quedó sin datos porque el OCR falló."""
    return receipt_view(
        await retry_ocr(session, principal.school_id, receipt_id, str(principal.id))
    )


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
    return file_response(receipt.file_path, receipt.mime_type)


@router.get("/{receipt_id}/confirmation")
async def receipt_confirmation(
    receipt_id: UUID,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    receipt = await Store(session, principal.school_id).receipt(receipt_id)
    if receipt is None:
        raise AppError(404, "RECEIPT_NOT_FOUND", "Comprobante no encontrado")
    require_family(principal, receipt.family_id)
    details = await confirmation(session, principal.school_id, receipt_id)
    if details is None:
        raise AppError(409, "PAYMENT_NOT_CONFIRMED", "El pago aún no está confirmado")
    return details


@router.get("/{receipt_id}/download")
async def download_receipt(
    receipt_id: UUID,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> Response:
    receipt = await Store(session, principal.school_id).receipt(receipt_id)
    if receipt is None:
        raise AppError(404, "RECEIPT_NOT_FOUND", "Comprobante no encontrado")
    require_family(principal, receipt.family_id)
    return file_response(receipt.file_path, receipt.mime_type)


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
        if state == "MATCHED":
            await update_family_promises(
                session, principal.school_id, receipt.family_id, today_guayaquil()
            )
    else:
        state = receipt.state
    return {"receipt_id": str(receipt_id), "state": state}
