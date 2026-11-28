from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tables import AuditEvent, Receipt


async def collections_digest(
    session: AsyncSession, school_id: UUID, day: date
) -> dict[str, object]:
    tz = ZoneInfo("America/Guayaquil")
    start = datetime.combine(day, time.min, tz)
    end = datetime.combine(day + timedelta(days=1), time.min, tz)
    matched = await session.scalar(
        select(func.count(func.distinct(AuditEvent.entity_id))).where(
            AuditEvent.school_id == school_id,
            AuditEvent.entity == "receipt",
            AuditEvent.new_state == "MATCHED",
            AuditEvent.created_at >= start,
            AuditEvent.created_at < end,
        )
    )
    pending = await session.execute(
        select(Receipt.state, func.count(Receipt.id), func.min(Receipt.created_at))
        .where(
            Receipt.school_id == school_id,
            Receipt.state.in_(("NEEDS_REVIEW", "PENDING_STATEMENT")),
        )
        .group_by(Receipt.state)
    )
    return {
        "date": day.isoformat(),
        "matched": int(matched or 0),
        "backlog": {
            state: {"count": count, "oldest_received_at": oldest.isoformat()}
            for state, count, oldest in pending
        },
    }
