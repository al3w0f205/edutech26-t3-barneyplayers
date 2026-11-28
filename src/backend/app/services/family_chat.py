import unicodedata
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import Principal
from app.models.tables import Receipt
from app.repositories.store import Store

RECEIPT_MESSAGES = {
    "RECEIVED": "El comprobante se recibió y está en procesamiento.",
    "EXTRACTED": "Los datos se extrajeron y el pago se está verificando.",
    "PENDING_STATEMENT": "El pago está pendiente de confirmación en el extracto bancario.",
    "MATCHED": "El pago está conciliado. Consulta tu saldo actualizado.",
    "NEEDS_REVIEW": "Colecturía está revisando el comprobante.",
    "REJECTED": "El comprobante fue rechazado. Consulta a colecturía antes de reenviarlo.",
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
        "answer": "Puedes preguntar por tu saldo, el vencimiento o el estado de un comprobante.",
    }
