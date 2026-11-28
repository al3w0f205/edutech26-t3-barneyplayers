from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.time import today_guayaquil
from app.domain.promises import promise_decision
from app.models.tables import Promise
from app.repositories.store import Store


async def create_promise(
    session: AsyncSession,
    school_id: UUID,
    family_id: UUID,
    due_date: date,
    amount: Decimal,
    actor: str,
    idempotency_key: str,
) -> Promise:
    if due_date < today_guayaquil():
        raise AppError(400, "PROMISE_DATE_INVALID", "La fecha debe ser futura")
    store = Store(session, school_id)
    async with session.begin():
        saved = await store.idempotency("create_promise", idempotency_key)
        if saved:
            promises = await store.promises(family_id)
            previous = next(
                (item for item in promises if str(item.id) == saved["promise_id"]), None
            )
            if previous:
                return previous
        if await store.family(family_id) is None:
            raise AppError(404, "FAMILY_NOT_FOUND", "Familia no encontrada")
        _, overdue = await store.family_balance(family_id)
        if amount > overdue:
            raise AppError(400, "PROMISE_AMOUNT_INVALID", "El monto excede el saldo vencido")
        promise = Promise(
            school_id=school_id,
            family_id=family_id,
            due_date=due_date,
            amount=amount,
            state="PENDING",
        )
        store.add(promise)
        await store.flush()
        store.audit("promise", promise.id, "created", actor, None, promise.state)
        store.record_idempotency("create_promise", idempotency_key, {"promise_id": str(promise.id)})
        return promise


async def update_family_promises(
    session: AsyncSession, school_id: UUID, family_id: UUID, as_of: date
) -> int:
    store = Store(session, school_id)
    async with session.begin():
        changed = 0
        for promise in await store.pending_promises(family_id):
            paid = await store.payment_sum_since(
                family_id, promise.created_at.date(), min(as_of, promise.due_date)
            )
            new_state = promise_decision(promise.amount, paid, promise.due_date, as_of)
            if new_state != promise.state:
                old = promise.state
                promise.state = new_state
                store.audit("promise", promise.id, "state_changed", "system", old, new_state)
                if new_state == "INCUMPLIDA":
                    store.event(
                        "promise.broken",
                        {"school_id": str(school_id), "family_id": str(family_id)},
                    )
                changed += 1
        return changed
