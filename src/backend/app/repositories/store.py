from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import today_guayaquil
from app.models.tables import (
    AuditEvent,
    BankMovement,
    BankStatement,
    Charge,
    Family,
    Match,
    OutboxEvent,
    Payment,
    PaymentAllocation,
    Receipt,
    ReceiptExtraction,
    SchoolSettings,
    Student,
)


class Store:
    def __init__(self, session: AsyncSession, school_id: UUID) -> None:
        self.session = session
        self.school_id = school_id

    async def settings(self) -> SchoolSettings:
        settings = await self.session.scalar(
            select(SchoolSettings).where(SchoolSettings.school_id == self.school_id)
        )
        if settings is None:
            settings = SchoolSettings(school_id=self.school_id)
            self.session.add(settings)
            await self.session.flush()
        return settings

    async def family(self, family_id: UUID) -> Family | None:
        return await self.session.scalar(
            select(Family).where(Family.school_id == self.school_id, Family.id == family_id)
        )

    async def student_codes(self, family_id: UUID) -> set[str]:
        result = await self.session.scalars(
            select(Student.code).where(
                Student.school_id == self.school_id, Student.family_id == family_id
            )
        )
        return set(result.all())

    async def receipt(self, receipt_id: UUID, *, lock: bool = False) -> Receipt | None:
        query = select(Receipt).where(Receipt.school_id == self.school_id, Receipt.id == receipt_id)
        if lock:
            query = query.with_for_update()
        return await self.session.scalar(query)

    async def receipt_by_hash(self, file_hash: str) -> Receipt | None:
        return await self.session.scalar(
            select(Receipt).where(
                Receipt.school_id == self.school_id, Receipt.file_sha256 == file_hash
            )
        )

    async def latest_extraction(self, receipt_id: UUID) -> ReceiptExtraction | None:
        return await self.session.scalar(
            select(ReceiptExtraction)
            .where(
                ReceiptExtraction.school_id == self.school_id,
                ReceiptExtraction.receipt_id == receipt_id,
            )
            .order_by(ReceiptExtraction.created_at.desc())
            .limit(1)
        )

    async def match(self, receipt_id: UUID) -> Match | None:
        return await self.session.scalar(
            select(Match).where(Match.school_id == self.school_id, Match.receipt_id == receipt_id)
        )

    async def movements_for_reference(self, bank: str, reference: str) -> list[BankMovement]:
        result = await self.session.scalars(
            select(BankMovement)
            .where(
                BankMovement.school_id == self.school_id,
                BankMovement.bank == bank,
                BankMovement.reference == reference,
            )
            .with_for_update()
        )
        return list(result.all())

    async def movement_used(self, movement_id: UUID) -> bool:
        count = await self.session.scalar(
            select(func.count(Payment.id)).where(
                Payment.school_id == self.school_id,
                Payment.bank_movement_id == movement_id,
            )
        )
        return bool(count)

    async def movement_by_id(self, movement_id: UUID) -> BankMovement | None:
        return await self.session.scalar(
            select(BankMovement).where(
                BankMovement.school_id == self.school_id, BankMovement.id == movement_id
            )
        )

    async def open_charges(self, family_id: UUID) -> list[tuple[Charge, Decimal]]:
        allocated = (
            select(
                PaymentAllocation.charge_id,
                func.sum(PaymentAllocation.amount).label("allocated"),
            )
            .where(PaymentAllocation.school_id == self.school_id)
            .group_by(PaymentAllocation.charge_id)
            .subquery()
        )
        result = await self.session.execute(
            select(Charge, (Charge.amount - func.coalesce(allocated.c.allocated, 0)))
            .join(Student, Student.id == Charge.student_id)
            .outerjoin(allocated, allocated.c.charge_id == Charge.id)
            .where(
                Charge.school_id == self.school_id,
                Student.school_id == self.school_id,
                Student.family_id == family_id,
                Charge.amount > func.coalesce(allocated.c.allocated, 0),
            )
            .order_by(Charge.due_date, Charge.id)
        )
        return [(charge, Decimal(balance)) for charge, balance in result.all()]

    async def family_balance(self, family_id: UUID) -> tuple[Decimal, Decimal]:
        charges = await self.open_charges(family_id)
        total = sum((balance for _, balance in charges), Decimal("0.00"))
        overdue = sum(
            (balance for charge, balance in charges if charge.due_date < today_guayaquil()),
            Decimal("0.00"),
        )
        return total, overdue

    async def pending_receipts(self) -> list[Receipt]:
        result = await self.session.scalars(
            select(Receipt).where(
                Receipt.school_id == self.school_id,
                Receipt.state == "PENDING_STATEMENT",
            )
        )
        return list(result.all())

    async def review_receipts(self, limit: int = 50) -> list[Receipt]:
        result = await self.session.scalars(
            select(Receipt)
            .where(Receipt.school_id == self.school_id, Receipt.state == "NEEDS_REVIEW")
            .order_by(Receipt.created_at)
            .limit(limit)
        )
        return list(result.all())

    async def history(self, entity_id: UUID) -> list[AuditEvent]:
        result = await self.session.scalars(
            select(AuditEvent)
            .where(AuditEvent.school_id == self.school_id, AuditEvent.entity_id == entity_id)
            .order_by(AuditEvent.created_at, AuditEvent.id)
        )
        return list(result.all())

    async def statement_by_hash(self, file_hash: str) -> BankStatement | None:
        return await self.session.scalar(
            select(BankStatement).where(
                BankStatement.school_id == self.school_id,
                BankStatement.file_sha256 == file_hash,
            )
        )

    async def movement_by_key(
        self, bank: str, reference: str, movement_date: date, amount: Decimal
    ) -> BankMovement | None:
        return await self.session.scalar(
            select(BankMovement).where(
                BankMovement.school_id == self.school_id,
                BankMovement.bank == bank,
                BankMovement.reference == reference,
                BankMovement.date == movement_date,
                BankMovement.amount == amount,
            )
        )

    def add(self, item: object) -> None:
        self.session.add(item)

    async def flush(self) -> None:
        await self.session.flush()

    def audit(
        self,
        entity: str,
        entity_id: UUID,
        action: str,
        actor: str,
        old_state: str | None = None,
        new_state: str | None = None,
    ) -> None:
        self.session.add(
            AuditEvent(
                school_id=self.school_id,
                entity=entity,
                entity_id=entity_id,
                action=action,
                actor=actor,
                old_state=old_state,
                new_state=new_state,
                payload={},
            )
        )

    def event(self, type_: str, payload: dict[str, str]) -> None:
        self.session.add(OutboxEvent(school_id=self.school_id, type=type_, payload=payload))
