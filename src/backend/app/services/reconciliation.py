import base64
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.image_quality import sharpness
from app.adapters.scoring import scoring_request
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.time import real_today, today_guayaquil
from app.domain.reconciliation import Candidate, Extraction, decide_match
from app.models.tables import Match, Payment, PaymentAllocation, Receipt
from app.repositories.store import Store
from app.schemas.receipts import ResolveInput
from app.services.receipts import set_state
from app.services.service_blocks import unblock_if_current


async def _apply_match(
    store: Store, receipt: Receipt, movement_id: UUID, actor: str, allocations: dict[UUID, Decimal]
) -> None:
    movement = await store.movement_by_id(movement_id)
    if movement is None:
        raise AppError(404, "MOVEMENT_NOT_FOUND", "Movimiento bancario no encontrado")
    if await store.movement_used(movement_id):
        raise AppError(409, "MOVEMENT_ALREADY_USED", "Movimiento ya conciliado")
    open_charges = dict(await store.open_charges(receipt.family_id))
    if not allocations or any(amount <= 0 for amount in allocations.values()):
        raise AppError(400, "ALLOCATION_INVALID", "Reparto inválido")
    if sum(allocations.values(), Decimal("0.00")) != movement.amount:
        raise AppError(400, "ALLOCATION_INVALID", "El reparto debe igualar el movimiento")
    by_id = {charge.id: balance for charge, balance in open_charges.items()}
    if any(
        charge_id not in by_id or amount > by_id[charge_id]
        for charge_id, amount in allocations.items()
    ):
        raise AppError(400, "ALLOCATION_INVALID", "Cargo ajeno o monto excesivo")
    payment = Payment(
        school_id=store.school_id,
        bank_movement_id=movement_id,
        family_id=receipt.family_id,
        amount=movement.amount,
    )
    store.add(payment)
    await store.flush()
    store.audit("payment", payment.id, "reconciled", actor, None, "MATCHED")
    if any(amount < by_id[charge_id] for charge_id, amount in allocations.items()):
        store.audit("payment", payment.id, "partial", actor)
    for charge_id, amount in allocations.items():
        store.add(
            PaymentAllocation(
                school_id=store.school_id, payment_id=payment.id, charge_id=charge_id, amount=amount
            )
        )
    await store.flush()
    set_state(store, receipt, "MATCHED", actor)
    existing = await store.match(receipt.id)
    if existing:
        existing.state = "MATCHED_AUTO" if actor == "system" else "MATCHED_MANUAL"
        existing.bank_movement_id = movement_id
        existing.reasons = []
    else:
        store.add(
            Match(
                school_id=store.school_id,
                receipt_id=receipt.id,
                bank_movement_id=movement_id,
                state="MATCHED_AUTO" if actor == "system" else "MATCHED_MANUAL",
                reasons=[],
            )
        )
    store.event(
        "payment.reconciled",
        {
            "school_id": str(store.school_id),
            "receipt_id": str(receipt.id),
            "payment_id": str(payment.id),
        },
    )
    # Desbloqueo automático de servicios no académicos si la familia quedó al día
    await unblock_if_current(store, receipt.family_id, actor)
    # El worker recalcula el riesgo de la familia con el pago ya registrado
    store.event(
        "risk.recompute",
        {"school_id": str(store.school_id), "family_id": str(receipt.family_id)},
    )


def image_is_blurry(receipt: Receipt) -> bool:
    """True si la foto está borrosa. Los PDF y lo que no se pueda leer no cuentan como borrosos."""
    minimum = get_settings().ocr_min_sharpness
    if minimum <= 0 or not receipt.mime_type.startswith("image/"):
        return False
    try:
        data = Path(receipt.file_path).read_bytes()
    except OSError:
        return False
    value = sharpness(data)
    return value is not None and value < minimum


def receipt_image_b64(receipt: Receipt) -> str | None:
    """Imagen del comprobante para el análisis forense (solo imágenes de hasta 2 MB)."""
    if not receipt.mime_type.startswith("image/"):
        return None
    path = Path(receipt.file_path)
    try:
        if path.stat().st_size > 2_000_000:
            return None
        return base64.b64encode(path.read_bytes()).decode()
    except OSError:
        return None


async def reconcile_receipt(session: AsyncSession, school_id: UUID, receipt_id: UUID) -> str:
    store = Store(session, school_id)
    async with session.begin():
        receipt = await store.receipt(receipt_id, lock=True)
        if receipt is None:
            raise AppError(404, "RECEIPT_NOT_FOUND", "Comprobante no encontrado")
        if receipt.state not in ("EXTRACTED", "PENDING_STATEMENT"):
            return receipt.state
        raw = await store.latest_extraction(receipt.id)
        if raw is None:
            raise AppError(409, "EXTRACTION_MISSING", "Falta la extracción")
        fields = raw.fields
        extraction = Extraction(
            bank=fields.get("bank"),
            reference=fields.get("reference"),
            date=date.fromisoformat(fields["date"]) if fields.get("date") else None,
            amount=Decimal(fields["amount"]) if fields.get("amount") else None,
            sender=fields.get("sender"),
            confidence=raw.confidence,
        )
        movements = (
            await store.movements_for_reference(extraction.bank, extraction.reference)
            if extraction.bank and extraction.reference
            else []
        )
        candidates = [
            Candidate(
                id=m.id,
                bank=m.bank,
                reference=m.reference,
                date=m.date,
                amount=m.amount,
                sender=m.sender,
                used=await store.movement_used(m.id),
            )
            for m in movements
        ]
        charges = await store.open_charges(receipt.family_id)
        charge_for_auto = next(
            (
                (charge, balance)
                for charge, balance in charges
                if extraction.amount == balance
                and extraction.date is not None
                and charge.due_date <= extraction.date
            ),
            None,
        )
        settings = await store.settings()
        family = await store.family(receipt.family_id)
        if family is None:
            raise AppError(404, "FAMILY_NOT_FOUND", "Familia no encontrada")
        decision = decide_match(
            extraction,
            candidates,
            confidence_threshold=settings.ocr_confidence_threshold,
            tolerance_cents=settings.match_tolerance_cents,
            date_tolerance_days=settings.match_date_tolerance_days,
            open_charge_balance=charge_for_auto[1] if charge_for_auto else Decimal("0.00"),
            student_count=len(await store.student_codes(receipt.family_id)),
            family_code=family.code,
            blurry_image=image_is_blurry(receipt),
        )
        detector: dict[str, object] = {}
        if get_settings().scoring_url:
            # Se evalúa siempre (también lo que ya va a revisión) para priorizar la bandeja.
            try:
                response = await scoring_request(
                    "POST",
                    "/comprobantes/evaluar",
                    {
                        "banco": extraction.bank,
                        "referencia": extraction.reference,
                        "fecha": extraction.date.isoformat() if extraction.date else None,
                        "monto": str(extraction.amount),
                        "subido_en": receipt.created_at.isoformat(),
                        "confianza_ocr": str(extraction.confidence),
                        # Fecha real: un comprobante de hoy no es "futuro" aunque la
                        # demo fije la fecha de negocio en enero 2026.
                        "hoy": max(today_guayaquil(), real_today()).isoformat(),
                        "imagen_base64": receipt_image_b64(receipt),
                        "extracto": [
                            {
                                "banco": item.bank,
                                "referencia": item.reference,
                                "fecha": item.date.isoformat(),
                                "monto": str(item.amount),
                            }
                            for item in movements
                        ],
                    },
                )
                if not isinstance(response, dict) or type(response.get("score")) is not int:
                    raise ValueError("Respuesta de scoring inválida")
                score = response["score"]
                if not 0 <= score <= 100:
                    raise ValueError("Score fuera de rango")
                reasons = response.get("razones", [])
                detector = {"score": score, "reasons": reasons}
                receipt.fraud_score = score
                receipt.fraud_reasons = (
                    [item for item in reasons if isinstance(item, dict)]
                    if isinstance(reasons, list)
                    else []
                )
            except (AppError, ValueError):
                detector = {"error": "SCORING_UNAVAILABLE"}
            store.audit("receipt", receipt.id, "detector_evaluated", "system", payload=detector)
        detector_score = detector.get("score")
        if decision.state != "NEEDS_REVIEW" and (
            "error" in detector or (isinstance(detector_score, int) and detector_score > 30)
        ):
            from app.domain.reconciliation import MatchDecision

            reason = "SCORING_UNAVAILABLE" if "error" in detector else "DETECTOR_REVIEW"
            decision = MatchDecision("NEEDS_REVIEW", (reason,), decision.movement_id)
        if decision.state == "MATCHED_AUTO" and decision.movement_id and charge_for_auto:
            await _apply_match(
                store,
                receipt,
                decision.movement_id,
                "system",
                {charge_for_auto[0].id: charge_for_auto[1]},
            )
        else:
            new_state = decision.state
            if new_state != receipt.state:
                set_state(store, receipt, new_state, "system")
            existing = await store.match(receipt.id)
            if existing:
                existing.state = new_state
                existing.reasons = list(decision.reasons)
            else:
                store.add(
                    Match(
                        school_id=school_id,
                        receipt_id=receipt.id,
                        state=new_state,
                        reasons=list(decision.reasons),
                        bank_movement_id=decision.movement_id,
                    )
                )
            if new_state == "NEEDS_REVIEW":
                store.event(
                    "receipt.needs_review",
                    {"school_id": str(school_id), "receipt_id": str(receipt.id)},
                )
        return receipt.state


async def resolve_receipt(
    session: AsyncSession,
    school_id: UUID,
    receipt_id: UUID,
    data: ResolveInput,
    actor: str,
    idempotency_key: str | None = None,
) -> str:
    store = Store(session, school_id)
    async with session.begin():
        if idempotency_key:
            saved = await store.idempotency("resolve_receipt", idempotency_key)
            if saved:
                return str(saved["state"])
        receipt = await store.receipt(receipt_id, lock=True)
        if receipt is None:
            raise AppError(404, "RECEIPT_NOT_FOUND", "Comprobante no encontrado")
        if receipt.state != "NEEDS_REVIEW":
            raise AppError(409, "INVALID_STATE_TRANSITION", "Caso ya resuelto")
        if data.action == "APPROVE":
            if data.movement_id is None:
                raise AppError(400, "MOVEMENT_REQUIRED", "Seleccione un movimiento")
            await _apply_match(store, receipt, data.movement_id, actor, data.allocations)
        elif data.action == "REJECT":
            if not data.reason:
                raise AppError(400, "REASON_REQUIRED", "Indique un motivo")
            set_state(store, receipt, "REJECTED", actor)
            store.event(
                "receipt.rejected", {"school_id": str(school_id), "receipt_id": str(receipt.id)}
            )
        elif data.action == "REQUEST_RESUBMIT":
            set_state(store, receipt, "RECEIVED", actor)
            store.event(
                "receipt.resubmit_requested",
                {"school_id": str(school_id), "receipt_id": str(receipt.id)},
            )
        else:
            raise AppError(400, "ACTION_INVALID", "Acción inválida")
        if idempotency_key:
            store.record_idempotency("resolve_receipt", idempotency_key, {"state": receipt.state})
        return receipt.state
