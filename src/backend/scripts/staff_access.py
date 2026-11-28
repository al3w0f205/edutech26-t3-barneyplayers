"""Provision staff access or rotate a password using a single-use link."""

import argparse
import asyncio
import secrets
from uuid import UUID

from sqlalchemy import select

from app.core.database import session_factory
from app.core.security import password_hash_async
from app.models.tables import AppUser, School
from app.repositories.auth_state import (
    issue_staff_access,
    purge_expired_auth_state,
    revoke_user_sessions,
)
from app.services.staff_mfa import enroll


async def manage(action: str, school: UUID | None, email: str, role: str) -> str:
    async with session_factory() as session, session.begin():
        if action == "purge":
            await purge_expired_auth_state(session)
            return "Estado vencido eliminado."
        if school is None or await session.get(School, school) is None:
            raise SystemExit("Colegio no encontrado")
        user = await session.scalar(
            select(AppUser)
            .where(AppUser.school_id == school, AppUser.email == email)
            .with_for_update()
        )
        if action == "invite":
            if user is not None:
                raise SystemExit("La cuenta ya existe. Usa reset si necesita una contraseña.")
            user = AppUser(
                school_id=school,
                email=email,
                role=role,
                password_hash=await password_hash_async(secrets.token_urlsafe(48)),
            )
            session.add(user)
            await session.flush()
        if user is None:
            raise SystemExit("Cuenta no encontrada")
        if action in {"disable", "role"}:
            if action == "disable":
                user.disabled = True
            else:
                user.role = role
            await revoke_user_sessions(session, user.id)
            return "Cuenta actualizada y sesiones revocadas."
        if user.disabled:
            raise SystemExit("Cuenta desactivada")
        if action == "enroll-mfa":
            return await enroll(session, user.id)
        raw = secrets.token_urlsafe(32)
        await issue_staff_access(session, user.id, raw)
    return raw


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["invite", "reset", "disable", "role", "purge", "enroll-mfa"]
    )
    parser.add_argument("--school", type=UUID)
    parser.add_argument("--email", default="")
    parser.add_argument("--role", choices=["ADMIN", "COLECTURIA", "DIRECCION"])
    args = parser.parse_args()
    email = args.email.strip().lower()
    if args.action != "purge" and (
        args.school is None or len(email) > 250 or email.count("@") != 1
    ):
        parser.error("Indica --school y --email válidos")
    if args.action in {"invite", "role"} and not args.role:
        parser.error("Indica --role")
    print(asyncio.run(manage(args.action, args.school, email, args.role or "")))


if __name__ == "__main__":
    main()
