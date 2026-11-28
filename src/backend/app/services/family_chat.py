import unicodedata
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import Principal
from app.core.time import today_guayaquil
from app.domain.early_payment import format_early_payment_clause
from app.models.tables import Receipt
from app.repositories.store import Store
from app.services.early_payment import quote_view, quotes_for_charges

RECEIPT_MESSAGES = {
    "RECEIVED": "El comprobante se recibió y está en procesamiento.",
    "EXTRACTED": "Los datos se extrajeron y el pago se está verificando.",
    "PENDING_STATEMENT": "El pago está pendiente de confirmación en el extracto bancario.",
    "MATCHED": "El pago está conciliado. Consulta tu saldo actualizado.",
    "NEEDS_REVIEW": "Colecturía está revisando el comprobante.",
    "REJECTED": "El comprobante fue rechazado. Consulta a colecturía antes de reenviarlo.",
}


EARLY_PAYMENT_REASONS = {
    "DISABLED": "El colegio no tiene activo el descuento por pronto pago.",
    "CONCEPT_EXCLUDED": "El descuento por pronto pago aplica solo a la pensión.",
    "PARTIAL_CHARGE_NOT_ELIGIBLE": "El descuento no aplica a cargos con abonos parciales.",
    "HAS_OVERDUE_DEBT": "El descuento requiere estar al día con los meses anteriores.",
    "PAST_CUTOFF": "La fecha límite para el descuento de este mes ya pasó.",
    "NOT_NEXT_CHARGE": "El descuento aplica solo a la próxima pensión por vencer.",
    "DISCOUNT_TOO_SMALL": "El descuento de este cargo es menor a un centavo.",
}


async def _early_payment_answer(store: Store, family_id: UUID) -> dict[str, object]:
    charges = await store.open_charges(family_id)
    if not charges:
        return {"intent": "early_payment", "answer": "No tienes cargos pendientes."}
    quotes = await quotes_for_charges(store, family_id, today_guayaquil(), charges)
    eligible = [(charge, quotes[charge.id]) for charge, _ in charges if quotes[charge.id].eligible]
    if not eligible:
        first = quotes[charges[0][0].id]
        return {
            "intent": "early_payment",
            "answer": EARLY_PAYMENT_REASONS.get(
                first.reason_code, "Por ahora no tienes descuento por pronto pago."
            ),
            "reason_code": first.reason_code,
        }
    lines = [
        format_early_payment_clause(
            charge.period, q.cutoff_date, q.discount_pct, q.net_amount, q.discount_amount
        )
        for charge, q in eligible
    ]
    return {
        "intent": "early_payment",
        "answer": " ".join(lines),
        "charges": [
            {"charge_id": str(charge.id), "period": charge.period, **quote_view(q)}
            for charge, q in eligible
        ],
    }


async def family_answer(
    session: AsyncSession, principal: Principal, message: str, receipt_id: UUID | None
) -> dict[str, object]:
    family_id = principal.family_id
    if principal.role != "GUARDIAN" or family_id is None:
        raise AppError(403, "FORBIDDEN", "Esta consulta es para representantes")
    store = Store(session, principal.school_id)
    normalized = unicodedata.normalize("NFKD", message.casefold())
    query = "".join(char for char in normalized if not unicodedata.combining(char))
    if receipt_id or any(term in query for term in ("comprobante", "mi pago", "transferencia")):
        statement = select(Receipt).where(
            Receipt.school_id == principal.school_id, Receipt.family_id == family_id
        )
        if receipt_id:
            statement = statement.where(Receipt.id == receipt_id)
        receipt = await session.scalar(
            statement.order_by(Receipt.created_at.desc(), Receipt.id.desc()).limit(1)
        )
        if receipt is None:
            if receipt_id:
                raise AppError(404, "RECEIPT_NOT_FOUND", "Comprobante no encontrado")
            return {"intent": "receipt", "answer": "No hay comprobantes registrados."}
        return {
            "intent": "receipt",
            "answer": RECEIPT_MESSAGES.get(receipt.state, "Consulta el estado con colecturía."),
            "receipt_id": str(receipt.id),
            "state": receipt.state,
        }
    if any(term in query for term in ("pronto pago", "descuento", "pago antes", "pagar antes")):
        return await _early_payment_answer(store, family_id)
    if any(term in query for term in ("vence", "vencimiento", "fecha limite")):
        charges = await store.open_charges(family_id)
        if not charges:
            return {"intent": "due_date", "answer": "No tienes cargos pendientes."}
        due = min(charge.due_date for charge, _ in charges)
        return {"intent": "due_date", "answer": f"Primer cargo pendiente: {due}.", "date": str(due)}
    if any(term in query for term in ("saldo", "debo", "deuda", "pendiente")):
        total, overdue = await store.family_balance(family_id)
        return {
            "intent": "balance",
            "answer": f"Saldo pendiente: USD {total:.2f}. Saldo vencido: USD {overdue:.2f}.",
            "balance": f"{total:.2f}",
            "overdue_balance": f"{overdue:.2f}",
        }
    return {
        "intent": "help",
        "answer": "Puedes preguntar por tu saldo, el vencimiento, el descuento por pronto pago "
        "o el estado de un comprobante.",
    }
