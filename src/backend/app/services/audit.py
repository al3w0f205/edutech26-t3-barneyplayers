"""Presentación segura de eventos de auditoría."""

from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.repositories.audit import AuditRepository, AuditRow

ZONE = ZoneInfo("America/Guayaquil")
SAFE_KEYS = frozenset(
    {
        "receipt_id",
        "payment_id",
        "plan_id",
        "statement_id",
        "family_id",
        "bank_movement_id",
        "reference",
        "representante_codigo",
        "service",
    }
)


def cursor_for(row: AuditRow) -> str:
    return f"{row.created_at.isoformat()}|{row.id}"


def parse_cursor(value: str | None) -> tuple[datetime, UUID] | None:
    if value is None:
        return None
    try:
        moment, identifier = value.rsplit("|", 1)
        parsed = datetime.fromisoformat(moment)
        if parsed.tzinfo is None:
            raise ValueError("timezone required")
        return parsed, UUID(identifier)
    except ValueError as exc:
        raise AppError(422, "AUDIT_CURSOR_INVALID", "Cursor de auditoría inválido") from exc


def present(row: AuditRow) -> dict[str, object]:
    details = {
        key: value
        for key, value in row.payload.items()
        if key in SAFE_KEYS
        and isinstance(value, str)
        and (
            key == "service" or key == "reference" or key == "representante_codigo" or _uuid(value)
        )
    }
    transition = f"{row.old_state or '—'} → {row.new_state or '—'}"
    summary = f"{row.entity} {row.action}: {transition}"
    if details:
        summary += "; " + ", ".join(f"{key}={value}" for key, value in details.items())
    return {
        "id": str(row.id),
        "cuando": row.created_at.astimezone(ZONE).isoformat(),
        "quien": row.actor,
        "entity": row.entity,
        "entity_id": str(row.entity_id),
        "action": row.action,
        "old_state": row.old_state,
        "new_state": row.new_state,
        "summary": summary,
    }


def _uuid(value: str) -> bool:
    try:
        UUID(value)
    except ValueError:
        return False
    return True


async def list_audit(
    session: AsyncSession,
    school_id: UUID,
    *,
    entity: str | None = None,
    entity_id: UUID | None = None,
    actor: str | None = None,
    action: str | None = None,
    desde: datetime | None = None,
    hasta: datetime | None = None,
    cursor: str | None = None,
    limit: int = 50,
) -> dict[str, object]:
    if desde and hasta and desde > hasta:
        raise AppError(422, "AUDIT_RANGE_INVALID", "Rango de fechas inválido")
    rows = await AuditRepository(session, school_id).list_rows(
        entity=entity,
        entity_id=entity_id,
        actor=actor,
        action=action,
        desde=desde,
        hasta=hasta,
        cursor=parse_cursor(cursor),
        limit=limit + 1,
    )
    page = rows[:limit]
    return {
        "items": [present(row) for row in page],
        "next_cursor": cursor_for(page[-1]) if len(rows) > limit and page else None,
    }


async def history(
    session: AsyncSession, school_id: UUID, entity: str, identifier: UUID
) -> list[dict[str, object]]:
    repo = AuditRepository(session, school_id)
    targets = [(entity, identifier)]
    if entity == "payment":
        receipt_id = await repo.related_receipt(identifier)
        if receipt_id:
            targets.append(("receipt", receipt_id))
    rows: list[AuditRow] = []
    for item_entity, item_id in targets:
        cursor: tuple[datetime, UUID] | None = None
        while True:
            batch = await repo.list_rows(
                entity=item_entity,
                entity_id=item_id,
                limit=200,
                cursor=cursor,
                ascending=True,
            )
            rows.extend(batch)
            if len(batch) < 200:
                break
            cursor = (batch[-1].created_at, batch[-1].id)
    rows.sort(key=lambda row: (row.created_at, row.id))
    return [present(row) for row in rows]
