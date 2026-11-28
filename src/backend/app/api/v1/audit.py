import base64
import binascii
import csv
import io
import re
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import Response
from openpyxl import Workbook
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal, require_roles
from app.domain.reports import escape_formula
from app.models.tables import AuditEvent
from app.repositories.audit import AuditFilters, events

router = APIRouter(prefix="/audit", tags=["audit"])
ZONE = ZoneInfo("America/Guayaquil")
Staff = Annotated[Principal, Depends(require_roles("ADMIN", "DIRECCION"))]
Database = Annotated[AsyncSession, Depends(get_session)]
SAFE_CODE = re.compile(r"[A-Za-z0-9_-]{1,50}\Z")


class AuditEntry(BaseModel):
    id: UUID
    at: datetime
    actor: str
    entity: str
    entity_id: UUID
    action: str
    old_state: str | None
    new_state: str | None
    summary: str

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "id": "bf351f5c-adaf-4e83-9b65-600879498330",
                    "at": "2026-11-28T08:12:00-05:00",
                    "actor": "Sistema",
                    "entity": "receipt",
                    "entity_id": "872ba081-7407-4c10-8926-ca2c2dd88f64",
                    "action": "state_changed",
                    "old_state": "EXTRACTED",
                    "new_state": "MATCHED",
                    "summary": "EXTRACTED → MATCHED",
                }
            ]
        }
    }


class AuditPage(BaseModel):
    items: list[AuditEntry]
    next_cursor: str | None


def decode_cursor(cursor: str | None) -> tuple[datetime, UUID] | None:
    if not cursor:
        return None
    try:
        value = base64.b64decode(cursor.encode(), altchars=b"-_", validate=True).decode()
        raw_date, uid = value.split("|")
        timepoint = datetime.fromisoformat(raw_date)
        if timepoint.tzinfo is None:
            raise ValueError
        return timepoint, UUID(uid)
    except (ValueError, UnicodeError, binascii.Error) as exc:
        raise AppError(400, "AUDIT_CURSOR_INVALID", "Cursor inválido") from exc


def filters(
    entity: Annotated[str | None, Query(max_length=50)] = None,
    entity_id: UUID | None = None,
    actor: Annotated[str | None, Query(max_length=100)] = None,
    action: Annotated[str | None, Query(max_length=50)] = None,
    desde: date | None = None,
    hasta: date | None = None,
) -> AuditFilters:
    if (desde and hasta and desde > hasta) or hasta == date.max:
        raise AppError(400, "AUDIT_DATES_INVALID", "Rango de fechas inválido")
    start = datetime.combine(desde, time.min, ZONE) if desde else None
    end = datetime.combine(hasta + timedelta(days=1), time.min, ZONE) if hasta else None
    return AuditFilters(entity, entity_id, actor, action, start, end)


def view(event: AuditEvent, role: str | None) -> AuditEntry:
    summary = f"{event.old_state or '—'} → {event.new_state}" if event.new_state else event.action
    if event.action == "detector_evaluated":
        score = event.payload.get("score")
        if type(score) is int and 0 <= score <= 100:
            summary = f"Puntaje del detector: {score}/100"
    elif event.entity == "bank_statement" and event.action == "imported":
        parser, version = event.payload.get("parser"), event.payload.get("version")
        if all(isinstance(item, str) and SAFE_CODE.fullmatch(item) for item in (parser, version)):
            summary = f"Extracto importado con {parser} v{version}"
    return AuditEntry(
        id=event.id,
        at=event.created_at.astimezone(ZONE),
        actor=role or ("Sistema" if event.actor in {"system", "n8n"} else "Usuario"),
        entity=event.entity,
        entity_id=event.entity_id,
        action=event.action,
        old_state=event.old_state,
        new_state=event.new_state,
        summary=summary,
    )


async def page(
    session: AsyncSession,
    school: UUID,
    filters_: AuditFilters,
    limit: int,
    cursor: str | None,
    *,
    chronological: bool = False,
) -> AuditPage:
    rows = await events(
        session, school, filters_, limit + 1, decode_cursor(cursor), chronological=chronological
    )
    marker = None
    if len(rows) > limit:
        last = rows[limit - 1][0]
        marker = base64.urlsafe_b64encode(
            f"{last.created_at.isoformat()}|{last.id}".encode()
        ).decode()
    return AuditPage(items=[view(event, role) for event, role in rows[:limit]], next_cursor=marker)


ValidatedFilters = Annotated[AuditFilters, Depends(filters)]
PageSize = Annotated[int, Query(ge=1, le=100)]
Cursor = Annotated[str | None, Query(max_length=180)]


@router.get("")
async def audit_list(
    principal: Staff,
    session: Database,
    filters_: ValidatedFilters,
    limit: PageSize = 50,
    cursor: Cursor = None,
) -> AuditPage:
    return await page(session, principal.school_id, filters_, limit, cursor)


@router.get("/export")
async def export_audit(
    principal: Staff,
    session: Database,
    filters_: ValidatedFilters,
    formato: Literal["csv", "xlsx"] = "csv",
) -> Response:
    rows = await events(session, principal.school_id, filters_, 5001)
    if len(rows) > 5000:
        raise AppError(413, "AUDIT_EXPORT_TOO_LARGE", "Acota el rango antes de exportar")
    headers = list(AuditEntry.model_fields)
    entries = (
        [
            escape_formula(str(value)) if value is not None else ""
            for value in view(event, role).model_dump(mode="json").values()
        ]
        for event, role in rows
    )
    if formato == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(headers)
        writer.writerows(entries)
        data = output.getvalue().encode("utf-8-sig")
        mime = "text/csv"
    else:
        output_bytes = io.BytesIO()
        book = Workbook(write_only=True)
        sheet = book.create_sheet("Auditoría")
        sheet.append(headers)
        for entry in entries:
            sheet.append(entry)
        book.save(output_bytes)
        data = output_bytes.getvalue()
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(
        data,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="auditoria.{formato}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/{entity}/{entity_id}")
async def audit_timeline(
    entity: Annotated[str, Path(max_length=50)],
    entity_id: UUID,
    principal: Staff,
    session: Database,
    limit: PageSize = 100,
    cursor: Cursor = None,
) -> AuditPage:
    return await page(
        session,
        principal.school_id,
        AuditFilters(entity, entity_id),
        limit,
        cursor,
        chronological=True,
    )
