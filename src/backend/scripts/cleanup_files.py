"""Delete settled receipt files after the configured retention period."""

import asyncio
from datetime import timedelta
from pathlib import Path

from app.core.config import get_settings
from app.core.database import session_factory
from app.core.time import now_utc
from app.repositories.store import Store


async def cleanup() -> int:
    root = Path(get_settings().file_store_path).resolve()
    cutoff = now_utc() - timedelta(days=30)
    removed = 0
    async with session_factory() as session:
        school_ids = await Store.school_ids(session)
        for school_id in school_ids:
            for raw in await Store(session, school_id).expired_receipt_files(cutoff):
                path = Path(raw).resolve()
                if path.is_relative_to(root) and path.is_file():
                    path.unlink()
                    removed += 1
    return removed


if __name__ == "__main__":
    print(f"Archivos expirados eliminados: {asyncio.run(cleanup())}")
