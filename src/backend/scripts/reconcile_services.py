"""Release orphan service blocks for families that are already current."""

import asyncio

from app.core.database import session_factory
from app.repositories.store import Store
from app.services.service_blocks import release_orphans


async def run() -> int:
    released = 0
    async with session_factory() as session:
        schools = await Store.school_ids(session)
        await session.rollback()
        for school_id in schools:
            released += await release_orphans(session, school_id)
    return released


if __name__ == "__main__":
    print(f"Servicios reactivados: {asyncio.run(run())}")
