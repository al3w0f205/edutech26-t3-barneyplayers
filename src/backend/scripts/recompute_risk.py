"""Recalcula el riesgo de todas las familias de todos los colegios (cron diario)."""

import asyncio
import json

from app.core.database import session_factory
from app.core.time import today_guayaquil
from app.repositories.store import Store
from app.services.risk import recompute_school


async def run() -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    async with session_factory() as session:
        schools = await Store.school_ids(session)
        await session.rollback()
        for school_id in schools:
            summary = await recompute_school(session, school_id, today_guayaquil())
            results.append({"school_id": str(school_id), **summary})
    return results


if __name__ == "__main__":
    for item in asyncio.run(run()):
        print(json.dumps(item, ensure_ascii=False))
