"""Load the official synthetic school data once. Requires SEED_ADMIN_PASSWORD.

SEED_STAFF (opcional) da de alta al personal en cada carga, para que un reinicio de la base no
borre los accesos: `correo:ROL,correo:ROL` con ROL en ADMIN, COLECTURIA o DIRECCION. Entran con
Google o piden una contraseña con `python -m scripts.staff_access reset`.
"""

import asyncio
import csv
import os
import secrets
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_DNS, UUID, uuid5

from sqlalchemy import select

from app.core.database import session_factory
from app.core.security import hash_password
from app.models.tables import (
    AppUser,
    BankMovement,
    BankStatement,
    Charge,
    Family,
    Guardian,
    Payment,
    PaymentAllocation,
    School,
    SchoolSettings,
    Student,
)

DATA = (
    Path(os.environ["SEED_DATA_DIR"])
    if "SEED_DATA_DIR" in os.environ
    else Path(__file__).resolve().parents[3] / "data" / "dataset-ficticio-colegio"
)
SCHOOL_ID = uuid5(NAMESPACE_DNS, "edumatch-demo-school")


def stable_id(kind: str, key: str) -> UUID:
    return uuid5(SCHOOL_ID, f"{kind}:{key}")


STAFF_ROLES = {"ADMIN", "COLECTURIA", "DIRECCION"}


def staff_from_env(raw: str) -> list[tuple[str, str]]:
    """`correo:ROL,correo:ROL` → [(correo, ROL)], sin repetir correos ni aceptar roles extraños."""
    staff: dict[str, str] = {}
    for item in raw.replace(";", ",").split(","):
        if not item.strip():
            continue
        email, _, role = item.strip().rpartition(":")
        email, role = email.strip().lower(), role.strip().upper()
        if email.count("@") != 1 or len(email) > 250 or role not in STAFF_ROLES:
            raise SystemExit(f"SEED_STAFF inválido: {item.strip()!r} (usa correo:ROL)")
        if email == "demo@example.test":
            continue
        staff[email] = role
    return sorted(staff.items())


def rows(name: str) -> list[dict[str, str]]:
    with (DATA / name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


async def seed() -> None:
    password = os.environ.get("SEED_ADMIN_PASSWORD")
    if not password or len(password) < 12:
        raise SystemExit("Defina SEED_ADMIN_PASSWORD (mínimo 12 caracteres)")
    staff = staff_from_env(os.environ.get("SEED_STAFF", ""))
    async with session_factory() as session, session.begin():
        existing = await session.scalar(select(School).where(School.id == SCHOOL_ID))
        if existing:
            print(f"Datos ya cargados. school_id={SCHOOL_ID}")
            return
        session.add(School(id=SCHOOL_ID, name="Colegio sintético EduMatch"))
        await session.flush()
        session.add(SchoolSettings(school_id=SCHOOL_ID))
        session.add(
            AppUser(
                school_id=SCHOOL_ID,
                email="demo@example.test",
                password_hash=hash_password(password),
                role="ADMIN",
            )
        )
        for email, role in staff:
            session.add(
                AppUser(
                    school_id=SCHOOL_ID,
                    email=email,
                    # Contraseña al azar: entran con Google o con un enlace de staff_access reset.
                    password_hash=hash_password(secrets.token_urlsafe(48)),
                    role=role,
                )
            )
        students = rows("estudiantes.csv")
        guardians = sorted({row["representante_codigo"] for row in students})
        for code in guardians:
            family_id = stable_id("family", code)
            session.add(Family(id=family_id, school_id=SCHOOL_ID, code=code))
        await session.flush()
        for code in guardians:
            family_id = stable_id("family", code)
            session.add(
                Guardian(
                    id=stable_id("guardian", code),
                    school_id=SCHOOL_ID,
                    family_id=family_id,
                    code=code,
                    name=f"Representante {code}",
                    email=f"{code.lower()}@example.test",
                )
            )
        await session.flush()
        for row in students:
            session.add(
                Student(
                    id=stable_id("student", row["codigo"]),
                    school_id=SCHOOL_ID,
                    family_id=stable_id("family", row["representante_codigo"]),
                    code=row["codigo"],
                    name=row["nombre_ficticio"],
                )
            )
        await session.flush()
        statement_id = stable_id("statement", "historical")
        session.add(
            BankStatement(
                id=statement_id,
                school_id=SCHOOL_ID,
                bank="SYNTHETIC",
                file_sha256="seed-historical-v1",
                date_from=date(2025, 9, 1),
                date_to=date(2026, 6, 30),
            )
        )
        await session.flush()
        student_to_family = {row["codigo"]: row["representante_codigo"] for row in students}
        movements: list[BankMovement] = []
        payments: list[Payment] = []
        allocations: list[PaymentAllocation] = []
        for row in rows("pensiones.csv"):
            key = f"{row['codigo_estudiante']}:{row['mes']}"
            charge_id = stable_id("charge", key)
            amount = Decimal(row["valor"]).quantize(Decimal("0.01"))
            session.add(
                Charge(
                    id=charge_id,
                    school_id=SCHOOL_ID,
                    student_id=stable_id("student", row["codigo_estudiante"]),
                    concept="PENSION",
                    period=row["mes"],
                    due_date=date.fromisoformat(f"{row['mes']}-10"),
                    amount=amount,
                )
            )
            if row["estado"] == "pagado" and row["fecha_pago"]:
                movement_id = stable_id("movement", key)
                payment_id = stable_id("payment", key)
                movements.append(
                    BankMovement(
                        id=movement_id,
                        school_id=SCHOOL_ID,
                        statement_id=statement_id,
                        bank="SYNTHETIC",
                        reference=f"SEED-{key}",
                        date=date.fromisoformat(row["fecha_pago"]),
                        amount=amount,
                        description="Pago histórico sintético",
                        raw={"source": "official_dataset"},
                    )
                )
                payments.append(
                    Payment(
                        id=payment_id,
                        school_id=SCHOOL_ID,
                        bank_movement_id=movement_id,
                        family_id=stable_id("family", student_to_family[row["codigo_estudiante"]]),
                        amount=amount,
                    )
                )
                allocations.append(
                    PaymentAllocation(
                        school_id=SCHOOL_ID,
                        payment_id=payment_id,
                        charge_id=charge_id,
                        amount=amount,
                    )
                )
        await session.flush()
        session.add_all(movements)
        await session.flush()
        session.add_all(payments)
        await session.flush()
        session.add_all(allocations)
    print(
        f"Datos cargados. school_id={SCHOOL_ID}; usuario=demo@example.test; "
        f"personal adicional: {len(staff)}"
    )


if __name__ == "__main__":
    asyncio.run(seed())
