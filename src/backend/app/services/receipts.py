import hashlib
import io
from pathlib import Path
from uuid import UUID, uuid4

from PIL import Image, UnidentifiedImageError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.domain.receipts import InvalidTransition, validate_transition
from app.models.tables import Receipt, ReceiptExtraction, ReceiptStudent
from app.repositories.store import Store
from app.schemas.receipts import ExtractionInput

Image.MAX_IMAGE_PIXELS = 20_000_000


def prepare_file(data: bytes) -> tuple[bytes, str]:
    if not data or len(data) > get_settings().max_upload_bytes:
        raise AppError(413, "FILE_SIZE_INVALID", "El archivo supera el tamaño permitido")
    if data.startswith(b"%PDF-"):
        return data, "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff"):
        try:
            image = Image.open(io.BytesIO(data))
            image.verify()
            image = Image.open(io.BytesIO(data))
            if image.width * image.height > 20_000_000:
                raise AppError(413, "FILE_SIZE_INVALID", "Imagen demasiado grande")
            clean = Image.new(image.mode, image.size)
            clean.paste(image)
            output = io.BytesIO()
            format_ = "PNG" if data.startswith(b"\x89PNG") else "JPEG"
            if format_ == "JPEG" and clean.mode not in ("RGB", "L"):
                clean = clean.convert("RGB")
            clean.save(output, format=format_)
            return output.getvalue(), "image/png" if format_ == "PNG" else "image/jpeg"
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
            raise AppError(415, "FILE_TYPE_INVALID", "Imagen inválida") from exc
    raise AppError(415, "FILE_TYPE_INVALID", "Solo se aceptan PNG, JPEG o PDF")


def receipt_view(receipt: Receipt) -> dict[str, object]:
    return {
        "id": receipt.id,
        "family_id": receipt.family_id,
        "state": receipt.state,
        "source": receipt.source,
        "student_codes": receipt.student_codes,
    }


def set_state(store: Store, receipt: Receipt, new_state: str, actor: str) -> None:
    old = receipt.state
    try:
        validate_transition(old, new_state)
    except InvalidTransition as exc:
        raise AppError(409, "INVALID_STATE_TRANSITION", "Transición de estado inválida") from exc
    receipt.state = new_state
    store.audit("receipt", receipt.id, "state_changed", actor, old, new_state)


async def submit_receipt(
    session: AsyncSession,
    school_id: UUID,
    family_id: UUID,
    student_codes: list[str],
    data: bytes,
    source: str,
    actor: str,
    idempotency_key: str | None = None,
) -> Receipt:
    clean, mime = prepare_file(data)
    file_hash = hashlib.sha256(data).hexdigest()
    store = Store(session, school_id)
    async with session.begin():
        await store.lock("receipt-file", file_hash)
        if idempotency_key:
            saved = await store.idempotency("submit_receipt", idempotency_key)
            if saved:
                previous = await store.receipt(UUID(saved["receipt_id"]))
                if previous is not None:
                    return previous
        if await store.family(family_id) is None:
            raise AppError(404, "FAMILY_NOT_FOUND", "Familia no encontrada")
        allowed = await store.student_codes(family_id)
        if not student_codes or not set(student_codes).issubset(allowed):
            raise AppError(400, "STUDENT_FAMILY_MISMATCH", "Estudiantes no pertenecen a la familia")
        existing = await store.receipt_by_hash(file_hash)
        if existing:
            raise AppError(409, "RECEIPT_DUPLICATE", f"Comprobante ya recibido: {existing.id}")
        root = Path(get_settings().file_store_path)
        root.mkdir(parents=True, exist_ok=True)
        extension = {"application/pdf": ".pdf", "image/png": ".png", "image/jpeg": ".jpg"}[mime]
        path = root / f"{uuid4().hex}{extension}"
        path.write_bytes(clean)
        receipt = Receipt(
            school_id=school_id,
            family_id=family_id,
            file_sha256=file_hash,
            file_path=str(path),
            mime_type=mime,
            source=source,
            state="RECEIVED",
            student_codes=student_codes,
        )
        store.add(receipt)
        await store.flush()
        for student_id, code in await store.family_students(family_id):
            if code in student_codes:
                store.add(
                    ReceiptStudent(
                        school_id=school_id, receipt_id=receipt.id, student_id=student_id
                    )
                )
        store.audit("receipt", receipt.id, "received", actor, None, "RECEIVED")
        store.event(
            "receipt.received", {"receipt_id": str(receipt.id), "school_id": str(school_id)}
        )
        if idempotency_key:
            store.record_idempotency(
                "submit_receipt", idempotency_key, {"receipt_id": str(receipt.id)}
            )
        return receipt


async def save_extraction(
    session: AsyncSession, school_id: UUID, receipt_id: UUID, data: ExtractionInput
) -> Receipt:
    store = Store(session, school_id)
    async with session.begin():
        receipt = await store.receipt(receipt_id, lock=True)
        if receipt is None:
            raise AppError(404, "RECEIPT_NOT_FOUND", "Comprobante no encontrado")
        if receipt.state != "RECEIVED":
            return receipt
        store.add(
            ReceiptExtraction(
                school_id=school_id,
                receipt_id=receipt_id,
                provider="n8n",
                model=data.model,
                prompt_version=data.prompt_version,
                fields=data.model_dump(mode="json"),
                confidence=data.confidence,
                tokens=data.tokens,
                latency_ms=data.latency_ms,
            )
        )
        settings = await store.settings()
        complete = all((data.bank, data.reference, data.date, data.amount))
        new_state = (
            "EXTRACTED"
            if complete and data.confidence >= settings.ocr_confidence_threshold
            else "NEEDS_REVIEW"
        )
        set_state(store, receipt, new_state, "n8n")
        if new_state == "NEEDS_REVIEW":
            store.event(
                "receipt.needs_review", {"receipt_id": str(receipt.id), "school_id": str(school_id)}
            )
        return receipt


async def retry_ocr(
    session: AsyncSession, school_id: UUID, receipt_id: UUID, actor: str
) -> Receipt:
    """Vuelve a pedir la lectura cuando el OCR no devolvió nada (p. ej., Gemini saturado)."""
    store = Store(session, school_id)
    async with session.begin():
        receipt = await store.receipt(receipt_id, lock=True)
        if receipt is None:
            raise AppError(404, "RECEIPT_NOT_FOUND", "Comprobante no encontrado")
        extraction = await store.latest_extraction(receipt_id)
        unread = extraction is None or extraction.confidence == 0
        if receipt.state != "NEEDS_REVIEW" or not unread:
            raise AppError(409, "OCR_RETRY_NOT_ALLOWED", "Solo se relee un comprobante sin datos")
        set_state(store, receipt, "RECEIVED", actor)
        store.event(
            "receipt.received", {"receipt_id": str(receipt.id), "school_id": str(school_id)}
        )
    return receipt
