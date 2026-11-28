"""Cobranza preventiva diaria de todos los colegios (programar a las 08:15 America/Guayaquil).

Recalcula el riesgo con el ML, envía recordatorios antes del vencimiento, prepara planes para
familias en mora y libera bloqueos de servicios de familias al día.

Uso: python -m scripts.run_collections [--dry-run] [--window-days N]
"""

import argparse
import asyncio
import json

from app.core.database import session_factory
from app.core.time import today_guayaquil
from app.repositories.store import Store
from app.services.collections import run_collections


async def run(dry_run: bool, window_days: int | None) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    async with session_factory() as session:
        schools = await Store.school_ids(session)
        await session.rollback()
        for school_id in schools:
            summary = await run_collections(
                session, school_id, today_guayaquil(), window_days, dry_run
            )
            results.append({"school_id": str(school_id), **summary})
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--window-days", type=int, default=None)
    args = parser.parse_args()
    for item in asyncio.run(run(args.dry_run, args.window_days)):
        compact = {k: v for k, v in item.items() if k not in ("reminders", "plans")}
        print(json.dumps(compact, ensure_ascii=False, default=str))
