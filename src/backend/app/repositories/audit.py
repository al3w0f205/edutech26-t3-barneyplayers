"""Lecturas de auditoría con aislamiento por colegio."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tables import AppUser, AuditEvent, Match, Payment


@dataclass(frozen=True)
class AuditRow:
    id: UUID
    created_at: datetime
    entity: str
    entity_id: UUID
    action: str
    old_state: str | None
    new_state: str | None
    actor: str
    payload: dict[str, object]


def copy_row(event: AuditEvent, actor: str) -> AuditRow:
    return AuditRow(
        event.id,
        event.created_at,
        event.entity,
        event.entity_id,
        event.action,
        event.old_state,
        event.new_state,
        actor,
        event.payload,
    )


class AuditRepository:
    def __init__(self, session: AsyncSession, school_id: UUID) -> None:
        self.session = session
        self.school_id = school_id

    async def list_rows(
        self,
        *,
        entity: str | None = None,
        entity_id: UUID | None = None,
        actor: str | None = None,
        action: str | None = None,
        desde: datetime | None = None,
        hasta: datetime | None = None,
        cursor: tuple[datetime, UUID] | None = None,
        limit: int = 50,
        ascending: bool = False,
    ) -> list[AuditRow]:
        # Actor puede ser un UUID o una etiqueta de sistema. La resolución de rol
        # se hace en una segunda lectura para evitar convertir texto arbitrario a UUID.
        query = select(AuditEvent).where(AuditEvent.school_id == self.school_id)
        if entity:
            query = query.where(AuditEvent.entity == entity)
        if entity_id:
            query = query.where(AuditEvent.entity_id == entity_id)
        if actor:
            query = query.where(AuditEvent.actor == actor)
        if action:
            query = query.where(AuditEvent.action == action)
        if desde:
            query = query.where(AuditEvent.created_at >= desde)
        if hasta:
            query = query.where(AuditEvent.created_at <= hasta)
        if cursor:
            moment, event_id = cursor
            pair = tuple_(AuditEvent.created_at, AuditEvent.id)
            query = query.where(
                pair > (moment, event_id) if ascending else pair < (moment, event_id)
            )
        order = (
            (AuditEvent.created_at.asc(), AuditEvent.id.asc())
            if ascending
            else (AuditEvent.created_at.desc(), AuditEvent.id.desc())
        )
        events = list((await self.session.scalars(query.order_by(*order).limit(limit))).all())
        ids: set[UUID] = set()
        for event in events:
            try:
                ids.add(UUID(event.actor))
            except ValueError:
                pass
        roles: dict[UUID, str] = {}
        if ids:
            result = await self.session.execute(
                select(AppUser.id, AppUser.role).where(
                    AppUser.school_id == self.school_id, AppUser.id.in_(ids)
                )
            )
            roles = dict(result.all())
        return [
            copy_row(
                event,
                roles.get(UUID(event.actor), "sistema") if _is_uuid(event.actor) else "sistema",
            )
            for event in events
        ]

    async def related_receipt(self, payment_id: UUID) -> UUID | None:
        return await self.session.scalar(
            select(Match.receipt_id)
            .join(Payment, Payment.bank_movement_id == Match.bank_movement_id)
            .where(
                Match.school_id == self.school_id,
                Payment.school_id == self.school_id,
                Payment.id == payment_id,
            )
            .limit(1)
        )


def _is_uuid(value: str) -> bool:
    try:
        UUID(value)
    except ValueError:
        return False
    return True
