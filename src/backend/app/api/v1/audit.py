"""Consulta y exportación de la bitácora para Dirección y Administración."""

import csv
import io
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from openpyxl import Workbook
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.security import Principal, require_roles
from app.domain.reports import escape_formula
from app.services.audit import history, list_audit

router = APIRouter(prefix="/audit", tags=["audit"])
staff = require_roles("DIRECCION", "ADMIN")
COLUMNS = ("cuando", "quien", "entity", "entity_id", "action", "old_state", "new_state", "summary")


@router.get(
    "",
    responses={
        200: {
            "description": "Eventos del colegio, del más reciente al más antiguo",
            "content": {
                "application/json": {
                    "example": {
                        "items": [
                            {
                                "id": "00000000-0000-4000-8000-000000000001",
                                "cuando": "2026-11-28T07:00:00-05:00",
                                "quien": "ADMIN",
                                "entity": "receipt",
                                "entity_id": "00000000-0000-4000-8000-000000000002",
                                "action": "approved",
                                "old_state": "NEEDS_REVIEW",
                                "new_state": "APPROVED",
                                "summary": "receipt approved: NEEDS_REVIEW → APPROVED",
                            }
                        ],
                        "next_cursor": None,
                    }
                }
            },
        }
    },
)
async def get_audit(
    entity: str | None = None,
    entity_id: UUID | None = None,
    actor: str | None = None,
    action: str | None = None,
    desde: datetime | None = None,
    hasta: datetime | None = None,
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(staff),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    return await list_audit(session, principal.school_id, entity=entity, entity_id=entity_id,
                            actor=actor, action=action, desde=desde, hasta=hasta,
                            cursor=cursor, limit=limit)  # fmt: skip


@router.get("/export")
async def export_audit(
    format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    entity: str | None = None,
    entity_id: UUID | None = None,
    actor: str | None = None,
    action: str | None = None,
    desde: datetime | None = None,
    hasta: datetime | None = None,
    principal: Principal = Depends(staff),
    session: AsyncSession = Depends(get_session),
) -> Response:
    items: list[dict[str, object]] = []
    cursor: str | None = None
    while True:
        result = await list_audit(
            session,
            principal.school_id,
            entity=entity,
            entity_id=entity_id,
            actor=actor,
            action=action,
            desde=desde,
            hasta=hasta,
            cursor=cursor,
            limit=200,
        )
        page = result["items"]
        assert isinstance(page, list)
        items.extend(page)
        next_cursor = result["next_cursor"]
        if not isinstance(next_cursor, str):
            break
        cursor = next_cursor
    if format == "csv":
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(COLUMNS)
        for item in items:
            writer.writerow([escape_formula(str(item.get(key) or "")) for key in COLUMNS])
        return Response(
            stream.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=audit.csv"},
        )
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Auditoria"
    sheet.append(COLUMNS)
    for item in items:
        sheet.append([escape_formula(str(item.get(key) or "")) for key in COLUMNS])
    output = io.BytesIO()
    workbook.save(output)
    return Response(
        output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=audit.xlsx"},
    )


@router.get("/{entity}/{id}")
async def get_history(
    entity: str,
    id: UUID,
    principal: Principal = Depends(staff),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    return {"items": await history(session, principal.school_id, entity, id)}
