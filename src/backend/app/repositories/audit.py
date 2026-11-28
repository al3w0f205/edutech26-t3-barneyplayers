from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import String, and_, cast, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tables import AppUser, AuditEvent, Match, Payment


@dataclass(frozen=True)
class AuditFilters:
    entity: str | None = None
    entity_id: UUID | None = None
    actor: str | None = None
    action: str | None = None
    since: datetime | None = None
    until: datetime | None = None


async def events(
    session: AsyncSession,
    school: UUID,
    filters: AuditFilters,
    limit: int,
    cursor: tuple[datetime, UUID] | None = None,
    *,
    chronological: bool = False,
) -> list[tuple[AuditEvent, str | None]]:
    statement = (
        select(AuditEvent, AppUser.role)
        .outerjoin(
            AppUser, and_(AppUser.school_id == school, cast(AppUser.id, String) == AuditEvent.actor)
        )
        .where(AuditEvent.school_id == school)
    )
    if filters.entity == "payment" and filters.entity_id and chronological:
        receipt_ids = (
            select(Match.receipt_id)
            .join(Payment, Payment.bank_movement_id == Match.bank_movement_id)
            .where(
                Match.school_id == school,
                Payment.school_id == school,
                Payment.id == filters.entity_id,
                Match.state.in_(("MATCHED_AUTO", "MATCHED_MANUAL")),
            )
        )
        statement = statement.where(
            or_(
                and_(AuditEvent.entity == "payment", AuditEvent.entity_id == filters.entity_id),
                and_(AuditEvent.entity == "receipt", AuditEvent.entity_id.in_(receipt_ids)),
            )
        )
    else:
        if filters.entity:
            statement = statement.where(AuditEvent.entity == filters.entity)
        if filters.entity_id:
            statement = statement.where(AuditEvent.entity_id == filters.entity_id)
    if filters.actor:
        statement = statement.where(
            or_(AuditEvent.actor == filters.actor, AppUser.role == filters.actor)
        )
    if filters.action:
        statement = statement.where(AuditEvent.action == filters.action)
    if filters.since:
        statement = statement.where(AuditEvent.created_at >= filters.since)
    if filters.until:
        statement = statement.where(AuditEvent.created_at < filters.until)
    order = tuple_(AuditEvent.created_at, AuditEvent.id)
    if cursor:
        statement = statement.where(order > cursor if chronological else order < cursor)
    if chronological:
        statement = statement.order_by(AuditEvent.created_at, AuditEvent.id)
    else:
        statement = statement.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
    found = await session.execute(statement.limit(limit))
    return [(event, role) for event, role in found.tuples()]
