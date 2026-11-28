from datetime import datetime
from typing import cast
from uuid import UUID

from sqlalchemy import Integer, case, func, select
from sqlalchemy import cast as sql_cast
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tables import AuditEvent, Match, Receipt
from app.services.receipts import receipt_view


async def worklist(
    session: AsyncSession, school: UUID, limit: int, offset: int
) -> list[dict[str, object]]:
    score = (
        select(sql_cast(AuditEvent.payload["score"].astext, Integer))
        .where(
            AuditEvent.school_id == school,
            AuditEvent.entity == "receipt",
            AuditEvent.entity_id == Receipt.id,
            AuditEvent.action == "detector_evaluated",
        )
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    entered = (
        select(func.max(AuditEvent.created_at))
        .where(
            AuditEvent.school_id == school,
            AuditEvent.entity == "receipt",
            AuditEvent.entity_id == Receipt.id,
            AuditEvent.new_state == "NEEDS_REVIEW",
        )
        .scalar_subquery()
    )
    since = func.coalesce(entered, Receipt.created_at)
    priority = case((score > 70, 0), (score > 30, 1), else_=2)
    rows = await session.execute(
        select(Receipt, Match.reasons, score, since, priority)
        .outerjoin(Match, (Match.receipt_id == Receipt.id) & (Match.school_id == school))
        .where(Receipt.school_id == school, Receipt.state == "NEEDS_REVIEW")
        .order_by(priority, since, Receipt.id)
        .offset(offset)
        .limit(limit)
    )
    return [
        {
            **receipt_view(cast(Receipt, receipt)),
            "priority": ("HIGH", "ELEVATED", "STANDARD")[cast(int, rank)],
            "review_since": cast(datetime, started).isoformat(),
            "detector_score": points,
            "reasons": reasons or [],
            "next_action": "VERIFY_BANK_MOVEMENT",
        }
        for receipt, reasons, points, started, rank in rows
    ]
