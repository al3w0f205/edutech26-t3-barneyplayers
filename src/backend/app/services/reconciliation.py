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
from app.domain.early_payment import ADJUSTMENT_KIND, EarlyPaymentQuote, early_payment_decision
from app.domain.reconciliation import Candidate, Extraction, MatchDecision, decide_match
from app.models.tables import ChargeAdjustment, Match, Payment, PaymentAllocation, Receipt
from app.repositories.store import Store
from app.schemas.receipts import ResolveInput
from app.services.early_payment import quotes_for_charges
from app.services.receipts import set_state
from app.services.service_blocks import unblock_if_current


async def _apply_match(
    store: Store,
    receipt: Receipt,
    movement_id: UUID,
    actor: str,
    allocations: dict[UUID, Decimal],
    adjustments: dict[UUID, EarlyPaymentQuote] | None = None,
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
    adjustments = adjustments or {}
    discounts = {charge_id: quote.discount_amount for charge_id, quote in adjustments.items()}
    if any(
        charge_id not in by_id or amount + discounts.get(charge_id, 0) > by_id[charge_id]
        for charge_id, amount in allocations.items()
    ):
        raise AppError(400, "ALLOCATION_INVALID", "Cargo ajeno o monto excesivo")
    # El descuento solo se aplica si el pago cubre exactamente el neto de ese cargo.
    for charge_id, quote in adjustments.items():
        if (
            not quote.eligible
            or allocations.get(charge_id) != quote.net_amount
            or by_id.get(charge_id) != quote.original_amount
        ):
            raise AppError(
                400,
                "EARLY_PAYMENT_NOT_ELIGIBLE",
                "El pago no cumple las condiciones del descuento por pronto pago",
            )
        # Bloqueo por cargo: dos comprobantes concurrentes no aplican el descuento dos veces.
        await store.lock("early_payment", str(charge_id))
        if await store.adjustment_exists(charge_id, ADJUSTMENT_KIND):
            raise AppError(409, "EARLY_PAYMENT_ALREADY_APPLIED", "El descuento ya fue aplicado")
    payment = Payment(
        school_id=store.school_id,
        bank_movement_id=movement_id,
        family_id=receipt.family_id,
        amount=movement.amount,
    )
    store.add(payment)
    await store.flush()
    store.audit("payment", payment.id, "reconciled", actor, None, "MATCHED")
    if any(
        amount + discounts.get(charge_id, 0) < by_id[charge_id]
        for charge_id, amount in allocations.items()
    ):
        store.audit("payment", payment.id, "partial", actor)
    for charge_id, amount in allocations.items():
        store.add(
            PaymentAllocation(
                school_id=store.school_id, payment_id=payment.id, charge_id=charge_id, amount=amount
            )
        )
    for charge_id, quote in adjustments.items():
        adjustment = ChargeAdjustment(
            school_id=store.school_id,
            charge_id=charge_id,
            payment_id=payment.id,
            kind=ADJUSTMENT_KIND,
            amount=quote.discount_amount,
            effective_date=movement.date,
            rule_snapshot={
                "discount_pct": str(quote.discount_pct),
                "cutoff_date": quote.cutoff_date.isoformat(),
                "movement_date": movement.date.isoformat(),
                "original_balance": str(quote.original_amount),
                "net_amount": str(quote.net_amount),
            },
            reason="Descuento por pronto pago",
            actor=actor,
        )
        store.add(adjustment)
        await store.flush()
        store.audit(
            "charge_adjustment",
            adjustment.id,
            "early_payment_applied",
            actor,
            payload={
                "charge_id": str(charge_id),
                "payment_id": str(payment.id),
                "discount_usd": str(quote.discount_amount),
                "net_usd": str(quote.net_amount),
            },
        )
    await store.flush()
    reasons = ["EARLY_PAYMENT_APPLIED"] if adjustments else []
    set_state(store, receipt, "MATCHED", actor)
    existing = await store.match(receipt.id)
    if existing:
        existing.state = "MATCHED_AUTO" if actor == "system" else "MATCHED_MANUAL"
        existing.bank_movement_id = movement_id
        existing.reasons = reasons
    else:
        store.add(
            Match(
                school_id=store.school_id,
                receipt_id=receipt.id,
                bank_movement_id=movement_id,
                state="MATCHED_AUTO" if actor == "system" else "MATCHED_MANUAL",
                reasons=reasons,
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
        student_count = len(await store.student_codes(receipt.family_id))
        decision = decide_match(
            extraction,
            candidates,
            confidence_threshold=settings.ocr_confidence_threshold,
            tolerance_cents=settings.match_tolerance_cents,
            date_tolerance_days=settings.match_date_tolerance_days,
            open_charge_balance=charge_for_auto[1] if charge_for_auto else Decimal("0.00"),
            student_count=student_count,
            family_code=family.code,
            blurry_image=image_is_blurry(receipt),
        )
        # Pronto pago: el monto no cuadra con el saldo completo, pero puede ser el neto con
        # descuento. La elegibilidad se evalúa con la fecha del extracto bancario, no del OCR.
        early_quote: tuple[UUID, EarlyPaymentQuote] | None = None
        if decision.reasons == ("MULTI_STUDENT_OR_PARTIAL",) and decision.movement_id:
            movement = await store.movement_by_id(decision.movement_id)
            if movement is not None:
                quotes = await quotes_for_charges(store, receipt.family_id, movement.date, charges)
                early, charge_id = early_payment_decision(
                    movement.amount,
                    quotes,
                    student_count,
                    auto=bool(settings.early_payment_auto_reconcile),
                )
                if early is not None and charge_id is not None:
                    decision = MatchDecision(early.state, early.reasons, decision.movement_id)
                    early_quote = (charge_id, quotes[charge_id])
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
            reason = "SCORING_UNAVAILABLE" if "error" in detector else "DETECTOR_REVIEW"
            # Si era pronto pago, colecturía debe ver la pista para aprobar con descuento.
            reasons = (reason, "EARLY_PAYMENT_CANDIDATE") if early_quote else (reason,)
            decision = MatchDecision("NEEDS_REVIEW", reasons, decision.movement_id)
        if decision.state == "MATCHED_AUTO" and decision.movement_id and early_quote:
            charge_id, quote = early_quote
            await _apply_match(
                store,
                receipt,
                decision.movement_id,
                "system",
                {charge_id: quote.net_amount},
                {charge_id: quote},
            )
        elif decision.state == "MATCHED_AUTO" and decision.movement_id and charge_for_auto:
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
            adjustments: dict[UUID, EarlyPaymentQuote] = {}
            if data.apply_early_payment_charge_ids:
                # El descuento lo recalcula el backend contra la fecha del extracto bancario;
                # nunca se acepta un monto de descuento enviado por el cliente.
                movement = await store.movement_by_id(data.movement_id)
                if movement is None:
                    raise AppError(404, "MOVEMENT_NOT_FOUND", "Movimiento bancario no encontrado")
                quotes = await quotes_for_charges(store, receipt.family_id, movement.date)
                for charge_id in dict.fromkeys(data.apply_early_payment_charge_ids):
                    quote = quotes.get(charge_id)
                    if quote is None or not quote.eligible:
                        raise AppError(
                            400,
                            "EARLY_PAYMENT_NOT_ELIGIBLE",
                            "Ese cargo no tiene derecho al descuento por pronto pago "
                            f"({quote.reason_code if quote else 'CHARGE_NOT_OPEN'})",
                        )
                    adjustments[charge_id] = quote
            await _apply_match(
                store, receipt, data.movement_id, actor, data.allocations, adjustments
            )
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
