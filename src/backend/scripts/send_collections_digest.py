"""Send a school digest. Run once daily after closing the local day."""

import argparse
import asyncio
from datetime import timedelta
from uuid import UUID, uuid5

from app.adapters.smtp import SmtpEmailNotifier
from app.core.database import session_factory
from app.core.time import today_guayaquil
from app.repositories.collections_digest import collections_digest
from app.repositories.store import Store


async def send(school: UUID, recipient: str, portal: str, preview: bool) -> None:
    day = today_guayaquil() - timedelta(days=1)
    async with session_factory() as session, session.begin():
        store = Store(session, school)
        key = str(uuid5(school, f"digest:{day}:{recipient.casefold()}"))
        if not preview and await store.idempotency("collections_digest", key):
            print("El resumen ya se envió a este destinatario.")
            return
        report = await collections_digest(session, school, day)
        body = (
            f"Conciliados el {day}: {report['matched']}\n"
            f"Pendientes actuales: {report['backlog']}\n"
            f"Revisar en EduMatch: {portal}\n"
        )
        if preview:
            print(body)
            return
        await SmtpEmailNotifier().send(recipient, f"EduMatch: resumen de {day}", body)
        store.record_idempotency("collections_digest", key, {"sent": True})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("school", type=UUID)
    parser.add_argument("recipient")
    parser.add_argument("portal")
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    asyncio.run(send(args.school, args.recipient, args.portal, args.preview))


if __name__ == "__main__":
    main()
