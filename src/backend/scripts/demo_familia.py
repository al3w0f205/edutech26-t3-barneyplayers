"""Familia de ejemplo para la demo con un comprobante REAL (idempotente).

Representante: Mathias Andrés Yupa Panchi (REP-205), padre de dos estudiantes:
- Arthur Bryan Beltrán Hernández (EST-241)
- Emily Cristina Suárez Orellana (EST-242)

Pensiones de septiembre a enero pagadas, febrero en adelante por vencer, y un cargo abierto
de USD 0.04 (materiales de Arthur). En la demo se transfiere ese valor de verdad a la cuenta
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
STUDENTS = (
    ("EST-241", "Arthur Bryan Beltrán Hernández"),
    ("EST-242", "Emily Cristina Suárez Orellana"),
)
PENSION = Decimal("185.00")
PAID_MONTHS = ("2025-09", "2025-10", "2025-11", "2025-12", "2026-01")
OPEN_MONTHS = ("2026-02", "2026-03", "2026-04", "2026-05", "2026-06")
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
                email="rep-205@example.test",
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
        for code, _ in STUDENTS:
            student_id = sid("student", code)
            for month in PAID_MONTHS + OPEN_MONTHS:
                key = f"{code}:{month}"
                charge_id = sid("charge", key)
                session.add(
                    Charge(
                        id=charge_id, school_id=SCHOOL_ID, student_id=student_id,
                        concept="PENSION", period=month,
                        due_date=date.fromisoformat(f"{month}-10"), amount=PENSION,
                    )
                )  # fmt: skip
                if month in PAID_MONTHS:
                    await session.flush()
                    movement_id, payment_id = sid("movement", key), sid("payment", key)
                    session.add(
                        BankMovement(
                            id=movement_id, school_id=SCHOOL_ID, statement_id=statement_id,
                            bank="SYNTHETIC", reference=f"DEMO-{key}",
                            date=date.fromisoformat(f"{month}-05"), amount=PENSION,
                            description="Pago histórico de la familia de ejemplo",
                            raw={"source": "demo_familia"},
                        )
                    )  # fmt: skip
                    await session.flush()
                    session.add(
                        Payment(
                            id=payment_id, school_id=SCHOOL_ID, bank_movement_id=movement_id,
                            family_id=family_id, amount=PENSION,
                        )
                    )  # fmt: skip
                    await session.flush()
                    session.add(
                        PaymentAllocation(
                            school_id=SCHOOL_ID, payment_id=payment_id,
                            charge_id=charge_id, amount=PENSION,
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
