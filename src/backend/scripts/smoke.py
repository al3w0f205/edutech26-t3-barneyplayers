"""Run the synthetic receipt -> statement -> extraction -> payment scenario once."""

import asyncio
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.core.database import session_factory
from app.repositories.store import Store
from app.schemas.receipts import ExtractionInput
from app.services.receipts import save_extraction, submit_receipt
from app.services.reconciliation import reconcile_receipt
from app.services.statements import import_statement
from scripts.seed import SCHOOL_ID, stable_id

DATA = Path(__file__).resolve().parents[3] / "data"


async def run() -> None:
    async with session_factory() as session:
        await import_statement(
            session,
            SCHOOL_ID,
            (DATA / "extracto_bancario_dia1.csv").read_bytes(),
            "smoke",
        )
    async with session_factory() as session:
        receipt = await submit_receipt(
            session,
            SCHOOL_ID,
            stable_id("family", "REP-013"),
            ["EST-015"],
            (DATA / "comprobantes" / "01_exacto_pichincha_EST015.png").read_bytes(),
            "web",
            "smoke",
        )
    async with session_factory() as session:
        await save_extraction(
            session,
            SCHOOL_ID,
            receipt.id,
            ExtractionInput(
                bank="Banco Pichincha",
                reference="TRX-20260190",
                date=date(2026, 1, 27),
                amount=Decimal("185.00"),
                sender="REP-013",
                confidence=Decimal("0.99"),
                model="synthetic-test",
            ),
        )
    async with session_factory() as session:
        state = await reconcile_receipt(session, SCHOOL_ID, receipt.id)
        balance, _ = await Store(session, SCHOOL_ID).family_balance(receipt.family_id)
    assert state == "MATCHED", state
    assert balance >= Decimal("0.00")
    print(f"Flujo sintético completo: receipt={receipt.id}, state={state}")


if __name__ == "__main__":
    asyncio.run(run())
