"""Audit, settlement, and scoring checks on the migrated PostgreSQL fixture."""

import asyncio
from datetime import date
from io import BytesIO
from uuid import UUID, uuid4

import httpx
from openpyxl import load_workbook
from sqlalchemy import select

from app.core.database import session_factory
from app.core.security import Principal, create_token
from app.core.time import today_guayaquil
from app.main import app
from app.models.tables import Payment, Receipt
from app.repositories.scoring_history import scoring_history
from app.repositories.store import Store
from app.services.service_access import reconcile_service_access, register_existing_block
from scripts.seed import SCHOOL_ID


async def run() -> None:
    async with session_factory() as db, db.begin():
        receipt = await db.scalar(
            select(Receipt).where(Receipt.school_id == SCHOOL_ID, Receipt.state == "MATCHED")
        )
        assert receipt is not None
        receipt_id = receipt.id
        family_id = receipt.family_id
        store = Store(db, SCHOOL_ID)
        store.audit("test", uuid4(), "=2+2", "system", payload={"private": "SECRET"})
        await register_existing_block(store, family_id, "TRANSPORTE")
        payment_id = await db.scalar(
            select(Payment.id)
            .where(Payment.school_id == SCHOOL_ID, Payment.family_id == family_id)
            .order_by(Payment.created_at.desc())
        )
        assert payment_id is not None
        store.audit("payment", payment_id, "partial", "system")
    async with session_factory() as db:
        assert await reconcile_service_access(db) == 1
        assert await reconcile_service_access(db) == 0
        snapshot = await scoring_history(db, SCHOOL_ID, today_guayaquil())
        assert snapshot["pensiones"] and "abono_parcial" in str(snapshot["eventos"])
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1"
    ) as client:

        def auth(role: str, school: UUID = SCHOOL_ID) -> dict[str, str]:
            return {"Authorization": f"Bearer {create_token(Principal(uuid4(), school, role))}"}

        staff = auth("DIRECCION")
        denied = await client.get("audit", headers=auth("COLECTURIA"))
        assert denied.status_code == 403
        foreign = await client.get("audit", headers=auth("ADMIN", uuid4()))
        assert foreign.json()["items"] == []
        first = (await client.get("audit?limit=1", headers=staff)).json()
        second = (
            await client.get(
                "audit", params={"limit": 1, "cursor": first["next_cursor"]}, headers=staff
            )
        ).json()
        assert first["items"][0]["id"] != second["items"][0]["id"]
        timeline = await client.get(f"audit/receipt/{receipt_id}", headers=staff)
        assert timeline.status_code == 200, timeline.text
        item = timeline.json()["items"][0]
        assert item["at"].endswith("-05:00")
        export = await client.get("audit/export?formato=xlsx&entity=test", headers=staff)
        assert export.status_code == 200, export.text
        parsed = load_workbook(BytesIO(export.content), read_only=True)
        records = list(parsed.active.values)
        assert "'=2+2" in records[1] and "SECRET" not in str(records)
        parsed.close()
        bad_date = await client.get(
            "audit", params={"desde": date.max.isoformat(), "hasta": "2026-01-01"}, headers=staff
        )
        assert bad_date.status_code == 400


if __name__ == "__main__":
    asyncio.run(run())
