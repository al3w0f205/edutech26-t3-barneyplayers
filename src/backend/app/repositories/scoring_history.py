from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import cast
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tables import (
    AuditEvent,
    BankMovement,
    Charge,
    Family,
    Payment,
    PaymentAllocation,
    Promise,
    Student,
)

ZONE = ZoneInfo("America/Guayaquil")


async def scoring_history(session: AsyncSession, school: UUID, as_of: date) -> dict[str, object]:
    paid = (
        select(
            PaymentAllocation.charge_id,
            func.sum(PaymentAllocation.amount).label("total"),
            func.max(BankMovement.date).label("last_date"),
        )
        .join(Payment, Payment.id == PaymentAllocation.payment_id)
        .join(BankMovement, BankMovement.id == Payment.bank_movement_id)
        .where(
            PaymentAllocation.school_id == school,
            Payment.school_id == school,
            BankMovement.school_id == school,
            BankMovement.date <= as_of,
        )
        .group_by(PaymentAllocation.charge_id)
        .subquery()
    )
    history = await session.execute(
        select(
            Student.code,
            Family.code,
            Charge.period,
            Charge.amount,
            Charge.due_date,
            paid.c.total,
            paid.c.last_date,
        )
        .join(Student, Student.id == Charge.student_id)
        .join(Family, Family.id == Student.family_id)
        .outerjoin(paid, paid.c.charge_id == Charge.id)
        .where(
            Charge.school_id == school,
            Student.school_id == school,
            Family.school_id == school,
            Charge.concept == "PENSION",
            Charge.due_date <= as_of,
        )
    )
    pensiones = []
    students = {}
    for row in history:
        student, family, month, amount, due, allocated, settled = cast(
            tuple[str, str, str, Decimal, date, Decimal | None, date | None], row._tuple()
        )
        fully_paid = settled is not None and (allocated or Decimal("0")) >= amount
        pensiones.append(
            {
                "codigo_estudiante": student,
                "mes": month,
                "valor": str(amount),
                "estado": "pagado" if fully_paid else "vencido" if due < as_of else "por_vencer",
                "fecha_pago": settled.isoformat() if fully_paid and settled else None,
                "fecha_vencimiento": due.isoformat(),
            }
        )
        students[student] = family

    until = datetime.combine(as_of + timedelta(days=1), time.min, ZONE)
    broken = await session.execute(
        select(Family.code, Promise.due_date)
        .join(Promise, Promise.family_id == Family.id)
        .join(AuditEvent, AuditEvent.entity_id == Promise.id)
        .where(
            Family.school_id == school,
            Promise.school_id == school,
            AuditEvent.school_id == school,
            AuditEvent.entity == "promise",
            AuditEvent.new_state == "INCUMPLIDA",
            AuditEvent.created_at < until,
        )
    )
    partial = await session.execute(
        select(Family.code, BankMovement.date)
        .join(Payment, Payment.family_id == Family.id)
        .join(BankMovement, BankMovement.id == Payment.bank_movement_id)
        .join(AuditEvent, AuditEvent.entity_id == Payment.id)
        .where(
            Family.school_id == school,
            Payment.school_id == school,
            BankMovement.school_id == school,
            BankMovement.date <= as_of,
            AuditEvent.school_id == school,
            AuditEvent.entity == "payment",
            AuditEvent.action == "partial",
            AuditEvent.created_at < until,
        )
    )
    return {
        "pensiones": pensiones,
        "estudiantes": [
            {"codigo": code, "representante_codigo": rep} for code, rep in students.items()
        ],
        "mes_objetivo": as_of.isoformat()[:7],
        "eventos": [
            {"representante_codigo": rep, "mes": day.isoformat()[:7], "promesa_incumplida": True}
            for rep, day in broken
        ]
        + [
            {"representante_codigo": rep, "mes": day.isoformat()[:7], "abono_parcial": True}
            for rep, day in partial
        ],
    }
