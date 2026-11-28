from uuid import UUID

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal, require_roles
from app.repositories.store import Store

router = APIRouter(prefix="/ops", tags=["operations"])


@router.get("/outbox")
async def outbox_counts(
    principal: Principal = Depends(require_roles("ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, int]:
    return await Store(session, principal.school_id).outbox_counts()


@router.post("/outbox/{event_id}/retry")
async def retry_event(
    event_id: UUID,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    principal: Principal = Depends(require_roles("ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    store = Store(session, principal.school_id)
    async with session.begin():
        event = await store.outbox_event(event_id)
        if event is None:
            raise AppError(404, "EVENT_NOT_FOUND", "Evento no encontrado")
        if event.state == "DELIVERED":
            raise AppError(409, "EVENT_ALREADY_DELIVERED", "Evento ya entregado")
        event.state = "PENDING"
        event.attempts = 0
        event.next_attempt_at = None
        store.audit("outbox_event", event.id, "retried", str(principal.id))
    return {"id": str(event_id), "state": "PENDING"}
