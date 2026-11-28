"""Confirm concurrent imports of one bank file produce one movement set."""

import asyncio
from pathlib import Path
from uuid import uuid4

from app.core.database import session_factory
from app.services.statements import import_statement
from scripts.seed import SCHOOL_ID

DATA = Path(__file__).resolve().parents[3] / "data" / "extracto_bancario_dia2.csv"


async def one(data: bytes) -> dict[str, object]:
    async with session_factory() as session:
        return await import_statement(session, SCHOOL_ID, data, "concurrency-smoke", str(uuid4()))


async def run() -> None:
    data = DATA.read_bytes()
    first, second = await asyncio.gather(one(data), one(data))
    assert first["statement_id"] == second["statement_id"]
    first_inserted, second_inserted = first["inserted"], second["inserted"]
    assert isinstance(first_inserted, int) and isinstance(second_inserted, int)
    assert sorted([first_inserted, second_inserted])[0] == 0
    print("Importación concurrente idempotente verificada")


if __name__ == "__main__":
    asyncio.run(run())
