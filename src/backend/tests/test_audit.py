from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest

from app.core.security import Principal, create_token
from app.main import app
from app.repositories.audit import AuditRow
from app.services.audit import cursor_for, parse_cursor, present


def test_audit_view_redacts_payload_and_uses_guayaquil_time() -> None:
    row = AuditRow(
        uuid4(),
        datetime(2026, 11, 28, 12, tzinfo=UTC),
        "receipt",
        uuid4(),
        "approved",
        "NEEDS_REVIEW",
        "APPROVED",
        "ADMIN",
        {"receipt_id": str(uuid4()), "ocr_text": "secreto", "name": "Persona sintética"},
    )
    item = present(row)
    assert item["cuando"] == "2026-11-28T07:00:00-05:00"
    assert "ocr_text" not in str(item)
    assert "Persona sintética" not in str(item)
    assert parse_cursor(cursor_for(row)) == (row.created_at, row.id)


@pytest.mark.asyncio
async def test_audit_rejects_guardian() -> None:
    token = create_token(Principal(uuid4(), uuid4(), "GUARDIAN", uuid4()))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/audit", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403
