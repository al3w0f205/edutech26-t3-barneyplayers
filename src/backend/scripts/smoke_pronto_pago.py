"""Recorrido del descuento por pronto pago sobre PostgreSQL real, con datos sintéticos.

Se ejecuta con BUSINESS_DATE=2026-03-01 sobre una base migrada y con seed. Crea familias
propias (REP-9xx) con una pensión de $200 que vence el 10/03/2026 y comprueba:
configuración idempotente y auditada, cotización en overview/chat/recordatorio, conciliación
en revisión y automática, saldos en cero en todas las vistas, ledger append-only, y que manda
la fecha del extracto bancario (pago tardío = abono parcial).
"""

import asyncio
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import psycopg
from sqlalchemy import select, text

from app.api.v1.collections import overview
from app.core.config import get_settings
from app.core.database import session_factory
from app.core.errors import AppError
from app.core.security import Principal
from app.models.tables import (
    AuditEvent,
    BankMovement,
    BankStatement,
    Charge,
    ChargeAdjustment,
    Family,
    Match,
    Receipt,
    ReceiptExtraction,
    Student,
)
from app.repositories.store import Store
from app.schemas.early_payment import EarlyPaymentSettings
from app.schemas.receipts import ResolveInput
from app.services.collections import _early_payment_clause
from app.services.early_payment import update_settings
from app.services.family_chat import family_answer
from app.services.reconciliation import reconcile_receipt, resolve_receipt
from scripts.seed import SCHOOL_ID

BANK = "Banco Pichincha"
DUE = date(2026, 3, 10)
ACTOR = str(uuid4())


async def make_family(number: int) -> tuple[UUID, UUID]:
    async with session_factory() as session, session.begin():
        family = Family(school_id=SCHOOL_ID, code=f"REP-{number}")
        session.add(family)
        await session.flush()
        student = Student(school_id=SCHOOL_ID, family_id=family.id, code=f"EST-{number}")
        session.add(student)
        await session.flush()
        charge = Charge(
            school_id=SCHOOL_ID,
            student_id=student.id,
            concept="PENSION",
            period="2026-03",
            due_date=DUE,
            amount=Decimal("200.00"),
        )
        session.add(charge)
        await session.flush()
        return family.id, charge.id


async def make_receipt(
    family_id: UUID, reference: str, amount: str, ocr_date: date, bank_date: date
) -> UUID:
    async with session_factory() as session, session.begin():
        statement = BankStatement(school_id=SCHOOL_ID, bank=BANK, file_sha256=uuid4().hex * 2)
        session.add(statement)
        await session.flush()
        session.add(
            BankMovement(
                school_id=SCHOOL_ID,
                statement_id=statement.id,
                bank=BANK,
                reference=reference,
                date=bank_date,
                amount=Decimal(amount),
            )
        )
        receipt = Receipt(
            school_id=SCHOOL_ID,
            family_id=family_id,
            file_sha256=uuid4().hex * 2,
            file_path="/tmp/sintetico.pdf",
            mime_type="application/pdf",
            state="EXTRACTED",
        )
        session.add(receipt)
        await session.flush()
        session.add(
            ReceiptExtraction(
                school_id=SCHOOL_ID,
                receipt_id=receipt.id,
                fields={
                    "bank": BANK,
                    "reference": reference,
                    "date": ocr_date.isoformat(),
                    "amount": amount,
                },
                confidence=Decimal("0.99"),
            )
        )
        return receipt.id


async def set_policy(auto: bool, key: str) -> dict[str, object]:
    async with session_factory() as session:
        return await update_settings(
            session,
            SCHOOL_ID,
            EarlyPaymentSettings(
                enabled=True,
                discount_pct=Decimal("3.00"),
                days_before_due=5,
                concepts=["pension"],
                require_no_overdue=True,
                auto_reconcile=auto,
            ),
            ACTOR,
            key,
        )


async def balance_of(charge_id: UUID) -> tuple[Decimal, Decimal, Decimal]:
    async with session_factory() as session:
        view = await session.scalar(
            text("SELECT balance FROM v_charge_balance WHERE id = :id"), {"id": charge_id}
        )
        as_of = await session.scalar(
            text("SELECT balance FROM charge_balance_as_of(:s, '2026-03-31') WHERE id = :id"),
            {"s": SCHOOL_ID, "id": charge_id},
        )
        family_id = await session.scalar(
            select(Student.family_id)
            .join(Charge, Charge.student_id == Student.id)
            .where(Charge.id == charge_id)
        )
        assert family_id is not None
        total, _ = await Store(session, SCHOOL_ID).family_balance(family_id)
        return Decimal(view), Decimal(as_of), total


async def match_of(receipt_id: UUID) -> Match:
    async with session_factory() as session:
        match = await session.scalar(select(Match).where(Match.receipt_id == receipt_id))
        assert match is not None
        return match


async def movement_of(receipt_id: UUID) -> UUID:
    match = await match_of(receipt_id)
    assert match.bank_movement_id is not None
    return match.bank_movement_id


async def main() -> None:
    # 1. Configuración: idempotente y auditada
    first = await set_policy(False, "pp-smoke-1")
    again = await set_policy(False, "pp-smoke-1")
    assert first == again and first["concepts"] == ["PENSION"], first
    async with session_factory() as session:
        audits = await session.scalar(
            select(AuditEvent.id).where(AuditEvent.action == "early_payment_updated").limit(1)
        )
        assert audits is not None

    # 2. Cotización visible antes de pagar: overview, chat y recordatorio
    family_q, charge_q = await make_family(990)
    async with session_factory() as session:
        guardian = Principal(uuid4(), SCHOOL_ID, "GUARDIAN", family_q)
        view = await overview(family_q, guardian, session)
        charges = view["open_charges"]
        assert isinstance(charges, list)
        quote = charges[0]["early_payment"]
        assert quote["eligible"] is True and quote["net_usd"] == "194.00", quote
        assert quote["cutoff_date"] == "2026-03-05"
    async with session_factory() as session:
        reply = await family_answer(session, guardian, "Hay descuento por pronto pago?", None)
        assert reply["intent"] == "early_payment" and "$194.00" in str(reply["answer"]), reply
    async with session_factory() as session:
        clause = await _early_payment_clause(
            Store(session, SCHOOL_ID), family_q, "2026-03", date(2026, 3, 1)
        )
        assert clause and "$194.00" in clause and "05/03/2026" in clause, clause

    # 3. Revisión humana: el sistema propone el descuento y colecturía aprueba en 1 clic
    family_a, charge_a = await make_family(991)
    receipt_a = await make_receipt(family_a, "PP-991", "194.00", date(2026, 3, 4), date(2026, 3, 4))
    async with session_factory() as session:
        assert await reconcile_receipt(session, SCHOOL_ID, receipt_a) == "NEEDS_REVIEW"
    assert (await match_of(receipt_a)).reasons == ["EARLY_PAYMENT_CANDIDATE"]
    async with session_factory() as session:
        state = await resolve_receipt(
            session,
            SCHOOL_ID,
            receipt_a,
            ResolveInput(
                action="APPROVE",
                movement_id=await movement_of(receipt_a),
                allocations={charge_a: Decimal("194.00")},
                apply_early_payment_charge_ids=[charge_a],
            ),
            ACTOR,
            "pp-resolve-a",
        )
        assert state == "MATCHED"
    assert await balance_of(charge_a) == (Decimal("0"), Decimal("0"), Decimal("0")), (
        await balance_of(charge_a)
    )
    async with session_factory() as session:
        adjustment = await session.scalar(
            select(ChargeAdjustment).where(ChargeAdjustment.charge_id == charge_a)
        )
        assert adjustment is not None and adjustment.amount == Decimal("6.00")
        assert adjustment.effective_date == date(2026, 3, 4)
        applied = await session.scalar(
            select(AuditEvent.id).where(
                AuditEvent.entity == "charge_adjustment", AuditEvent.entity_id == adjustment.id
            )
        )
        assert applied is not None
        partial = await session.scalar(
            select(AuditEvent.id)
            .where(AuditEvent.action == "partial")
            .where(AuditEvent.actor == ACTOR)
        )
        assert partial is None, "un pago con descuento no es un abono parcial"

    # 4. Ledger: único por cargo, append-only y nunca por encima del cargo
    url = get_settings().database_url.replace("+psycopg", "")
    with psycopg.connect(url) as connection:
        insert = (
            "INSERT INTO charge_adjustment (id, school_id, charge_id, kind, amount, "
            "effective_date, actor) VALUES (%s, %s, %s, %s, %s, '2026-03-04', 'smoke')"
        )
        try:
            connection.execute(
                insert, (uuid4(), SCHOOL_ID, charge_a, "EARLY_PAYMENT_DISCOUNT", "6.00")
            )
            connection.commit()
            raise AssertionError("descuento duplicado aceptado")
        except psycopg.errors.UniqueViolation:
            connection.rollback()
        try:
            connection.execute(insert, (uuid4(), SCHOOL_ID, charge_a, "MANUAL", "1.00"))
            connection.commit()
            raise AssertionError("ajuste por encima del cargo aceptado")
        except psycopg.errors.CheckViolation:
            connection.rollback()
        try:
            connection.execute(
                "UPDATE charge_adjustment SET amount = 1 WHERE charge_id = %s", (charge_a,)
            )
            raise AssertionError("ajuste modificado")
        except psycopg.errors.RaiseException:
            connection.rollback()

    # 5. Manda el extracto: OCR dice 04/03 pero el banco registró el 07/03 (fuera de plazo)
    family_b, charge_b = await make_family(992)
    receipt_b = await make_receipt(family_b, "PP-992", "194.00", date(2026, 3, 4), date(2026, 3, 7))
    async with session_factory() as session:
        assert await reconcile_receipt(session, SCHOOL_ID, receipt_b) == "NEEDS_REVIEW"
    assert (await match_of(receipt_b)).reasons == ["MULTI_STUDENT_OR_PARTIAL"]
    movement_b = await movement_of(receipt_b)
    async with session_factory() as session:
        try:
            await resolve_receipt(
                session,
                SCHOOL_ID,
                receipt_b,
                ResolveInput(
                    action="APPROVE",
                    movement_id=movement_b,
                    allocations={charge_b: Decimal("194.00")},
                    apply_early_payment_charge_ids=[charge_b],
                ),
                ACTOR,
            )
            raise AssertionError("descuento aplicado fuera de plazo")
        except AppError as error:
            assert error.code == "EARLY_PAYMENT_NOT_ELIGIBLE", error.code
    async with session_factory() as session:
        await resolve_receipt(
            session,
            SCHOOL_ID,
            receipt_b,
            ResolveInput(
                action="APPROVE",
                movement_id=movement_b,
                allocations={charge_b: Decimal("194.00")},
            ),
            ACTOR,
        )
    view_b, as_of_b, total_b = await balance_of(charge_b)
    assert view_b == as_of_b == total_b == Decimal("6.00"), (view_b, as_of_b, total_b)

    # 6. Modo automático: concilia sin intervención y deja el cargo en cero
    await set_policy(True, "pp-smoke-auto")
    family_c, charge_c = await make_family(993)
    receipt_c = await make_receipt(family_c, "PP-993", "194.00", date(2026, 3, 5), date(2026, 3, 5))
    async with session_factory() as session:
        assert await reconcile_receipt(session, SCHOOL_ID, receipt_c) == "MATCHED"
    match_c = await match_of(receipt_c)
    assert match_c.state == "MATCHED_AUTO" and match_c.reasons == ["EARLY_PAYMENT_APPLIED"]
    assert (await balance_of(charge_c))[2] == Decimal("0")

    # 6b. La mora se mide el día del pago: febrero vencido y pagado el 08/03 no habilita
    # el descuento de marzo pagado el 04/03, aunque al conciliar ya esté saldado.
    family_d, _ = await make_family(994)
    async with session_factory() as session, session.begin():
        student_d = await session.scalar(select(Student.id).where(Student.family_id == family_d))
        session.add(
            Charge(
                school_id=SCHOOL_ID,
                student_id=student_d,
                concept="PENSION",
                period="2026-02",
                due_date=date(2026, 2, 10),
                amount=Decimal("200.00"),
            )
        )
    receipt_feb = await make_receipt(
        family_d, "PP-994F", "200.00", date(2026, 3, 8), date(2026, 3, 8)
    )
    async with session_factory() as session:
        assert await reconcile_receipt(session, SCHOOL_ID, receipt_feb) == "MATCHED"
    receipt_mar = await make_receipt(
        family_d, "PP-994M", "194.00", date(2026, 3, 4), date(2026, 3, 4)
    )
    async with session_factory() as session:
        assert await reconcile_receipt(session, SCHOOL_ID, receipt_mar) == "NEEDS_REVIEW"
    assert (await match_of(receipt_mar)).reasons == ["MULTI_STUDENT_OR_PARTIAL"]

    # 7. Riesgo: el cargo con descuento cuenta como pagado completo
    async with session_factory() as session:
        histories, _, _ = await Store(session, SCHOOL_ID).risk_inputs(family_c, date(2026, 3, 31))
        assert histories[0].amount == Decimal("194.00"), histories

    await set_policy(False, "pp-smoke-off")
    print("smoke_pronto_pago OK")


if __name__ == "__main__":
    asyncio.run(main())
