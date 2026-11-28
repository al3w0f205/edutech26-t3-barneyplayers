"""Familia de ejemplo para la demo con un comprobante REAL (idempotente).

Representante: Mathias Andrés Yupa Panchi (REP-205), padre de dos estudiantes:
- Arthur Bryan Beltrán Hernández (EST-241)
- Emily Cristina Suárez Orellana (EST-242)

Historial moroso: paga de golpe cada 2-3 meses, tarde, a veces solo de un hijo y a veces nada
(~USD 740 vencidos a fin de enero), así que el ML lo marca en riesgo alto y se le prepara un
plan. Además tiene un cargo abierto de USD 0.04 (materiales de Arthur).
En la demo se transfiere ese valor de verdad a la cuenta
del colegio: el extracto trae el movimiento real y el comprobante se concilia solo.

Los nombres son de integrantes del equipo, usados con su consentimiento. Va aparte del seed
para que el dataset oficial siga siendo 100 % sintético.

Uso: python -m scripts.demo_familia
"""

import asyncio
from datetime import date
from decimal import Decimal
from uuid import NAMESPACE_DNS, UUID, uuid5

from sqlalchemy import select

from app.core.database import session_factory
from app.models.tables import (
    BankMovement,
    BankStatement,
    Charge,
    Family,
    Guardian,
    Payment,
    PaymentAllocation,
    Student,
)

SCHOOL_ID = uuid5(NAMESPACE_DNS, "edumatch-demo-school")
FAMILY = "REP-205"
GUARDIAN_NAME = "Mathias Andrés Yupa Panchi"
GUARDIAN_EMAIL = "mathiasyupa04@gmail.com"
STUDENTS = (
    ("EST-241", "Arthur Bryan Beltrán Hernández"),
    ("EST-242", "Emily Cristina Suárez Orellana"),
)
PENSION = Decimal("185.00")
MONTHS = tuple(f"{y}-{m:02d}" for y, ms in ((2025, range(9, 13)), (2026, range(1, 7))) for m in ms)
# (fecha del depósito, pensiones que cubre). Lo que no aparece queda vencido:
# Arthur noviembre, Emily diciembre y enero de los dos → ~USD 740 en mora a fin de enero.
LUMP_PAYMENTS = (
    ("2025-11-24", ("EST-241:2025-09", "EST-241:2025-10", "EST-242:2025-09", "EST-242:2025-11")),
    ("2026-01-26", ("EST-241:2025-12", "EST-242:2025-10")),
)
DEMO_CHARGE = Decimal("0.04")


def sid(kind: str, key: str) -> UUID:
    return uuid5(SCHOOL_ID, f"demo-familia:{kind}:{key}")


async def run() -> str:
    async with session_factory() as session, session.begin():
        if await session.scalar(
            select(Family.id).where(Family.school_id == SCHOOL_ID, Family.code == FAMILY)
        ):
            return f"{FAMILY} ya existe"
        family_id = sid("family", FAMILY)
        session.add(Family(id=family_id, school_id=SCHOOL_ID, code=FAMILY))
        await session.flush()
        session.add(
            Guardian(
                id=sid("guardian", FAMILY),
                school_id=SCHOOL_ID,
                family_id=family_id,
                code=FAMILY,
                name=GUARDIAN_NAME,
                email=GUARDIAN_EMAIL,
            )
        )
        statement_id = sid("statement", "historico")
        session.add(
            BankStatement(
                id=statement_id,
                school_id=SCHOOL_ID,
                bank="SYNTHETIC",
                file_sha256=sid("hash", "historico").hex * 2,
            )
        )
        for code, name in STUDENTS:
            student_id = sid("student", code)
            session.add(
                Student(
                    id=student_id, school_id=SCHOOL_ID, family_id=family_id, code=code, name=name
                )
            )
        await session.flush()
        charge_ids: dict[str, UUID] = {}
        for code, _ in STUDENTS:
            for month in MONTHS:
                key = f"{code}:{month}"
                charge_ids[key] = sid("charge", key)
                session.add(
                    Charge(
                        id=charge_ids[key], school_id=SCHOOL_ID,
                        student_id=sid("student", code), concept="PENSION", period=month,
                        due_date=date.fromisoformat(f"{month}-10"), amount=PENSION,
                    )
                )  # fmt: skip
        await session.flush()
        # Historial moroso: paga de golpe cada ~2-3 meses, tarde, a veces de un solo hijo
        for paid_on, keys in LUMP_PAYMENTS:
            total = PENSION * len(keys)
            movement_id, payment_id = sid("movement", paid_on), sid("payment", paid_on)
            session.add(
                BankMovement(
                    id=movement_id, school_id=SCHOOL_ID, statement_id=statement_id,
                    bank="SYNTHETIC", reference=f"DEMO-{paid_on}", date=date.fromisoformat(paid_on),
                    amount=total, description="Pago acumulado de la familia de ejemplo",
                    raw={"source": "demo_familia"},
                )
            )  # fmt: skip
            await session.flush()
            session.add(
                Payment(
                    id=payment_id, school_id=SCHOOL_ID, bank_movement_id=movement_id,
                    family_id=family_id, amount=total,
                )
            )  # fmt: skip
            await session.flush()
            for key in keys:
                session.add(
                    PaymentAllocation(
                        school_id=SCHOOL_ID, payment_id=payment_id,
                        charge_id=charge_ids[key], amount=PENSION,
                    )
                )  # fmt: skip
        # Cargo abierto que se paga en vivo con la transferencia real
        session.add(
            Charge(
                id=sid("charge", "EST-241:materiales"), school_id=SCHOOL_ID,
                student_id=sid("student", "EST-241"), concept="MATERIALES", period="2026-01",
                due_date=date(2026, 1, 20), amount=DEMO_CHARGE,
            )
        )  # fmt: skip
    return f"{FAMILY} creada: {GUARDIAN_NAME} con {', '.join(n for _, n in STUDENTS)}"


if __name__ == "__main__":
    print(asyncio.run(run()))
