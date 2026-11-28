import argparse
import asyncio
from typing import cast
from uuid import UUID

from app.core.database import session_factory
from app.repositories.store import Store
from app.services.service_access import (
    ServiceCode,
    reconcile_service_access,
    register_existing_block,
)


async def run(args: argparse.Namespace) -> None:
    async with session_factory() as session:
        if args.command == "reconcile":
            print(f"Servicios reactivados: {await reconcile_service_access(session)}")
            return
        async with session.begin():
            store = Store(session, args.school)
            if await store.family(args.family) is None:
                raise SystemExit("Familia no encontrada en el colegio")
            await register_existing_block(store, args.family, cast(ServiceCode, args.service))


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("register-existing-block")
    add.add_argument("--school", type=UUID, required=True)
    add.add_argument("--family", type=UUID, required=True)
    add.add_argument(
        "--service", choices=["TRANSPORTE", "ALIMENTACION", "EXTRACURRICULAR"], required=True
    )
    commands.add_parser("reconcile")
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
