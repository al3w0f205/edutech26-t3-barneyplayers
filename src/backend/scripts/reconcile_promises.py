"""Set fulfilled or broken promises from reconciled payments."""

import asyncio

from app.core.database import session_factory
from app.core.time import today_guayaquil
from app.repositories.store import Store
from app.services.promises import update_family_promises


async def run() -> int:
    changed = 0
    async with session_factory() as session:
        schools = await Store.school_ids(session)
        await session.rollback()
        for school_id in schools:
            families = await Store(session, school_id).family_ids()
            await session.rollback()
            for family_id in families:
                changed += await update_family_promises(
                    session, school_id, family_id, today_guayaquil()
                )
    return changed


if __name__ == "__main__":
    print(f"Promesas actualizadas: {asyncio.run(run())}")
