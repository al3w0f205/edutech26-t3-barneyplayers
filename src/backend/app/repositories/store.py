from datetime import date, datetime
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.time import today_guayaquil
from app.domain.reconciliation import reference_key
from app.domain.risk import ChargeHistory
from app.models.tables import (
    ApiUsage,
    AuditEvent,
    BankMovement,
    BankStatement,
    Charge,
    ChargeAdjustment,
    ContactLog,
    Family,
    Guardian,
    IdempotencyRecord,
    Installment,
    Match,
    OutboxEvent,
    Payment,
    PaymentAllocation,
    PaymentPlan,
    PaymentPlanCharge,
    Promise,
    Receipt,
    ReceiptExtraction,
    RiskAssessment,
    School,
    SchoolSettings,
    ServiceBlock,
    Student,
)


class Store:
    def __init__(self, session: AsyncSession, school_id: UUID) -> None:
        self.session = session
        self.school_id = school_id

    async def lock(self, category: str, value: str) -> None:
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"{category}:{self.school_id}:{value}"},
        )

    @staticmethod
    async def school_ids(session: AsyncSession) -> list[UUID]:
        result = await session.scalars(select(School.id))
        return list(result.all())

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

    async def list_families(self, search: str, limit: int) -> list[tuple[UUID, str]]:
        result = await self.session.execute(
            select(Family.id, Family.code)
            .where(Family.school_id == self.school_id, Family.code.ilike(f"%{search}%"))
            .order_by(Family.code)
            .limit(limit)
        )
        return [(family_id, code) for family_id, code in result.all()]

    async def lookup_families(self, query: str, limit: int) -> list[dict[str, Any]]:
        """Familias por código de representante, código de estudiante o nombre (sin mayúsculas)."""
        pattern = f"%{query}%"
        matching = (
            select(Family.id)
            .outerjoin(Guardian, Guardian.family_id == Family.id)
            .outerjoin(Student, Student.family_id == Family.id)
            .where(
                Family.school_id == self.school_id,
                Family.code.ilike(pattern)
                | Guardian.name.ilike(pattern)
                | Student.code.ilike(pattern)
                | Student.name.ilike(pattern),
            )
            .distinct()
            .limit(limit)
        )
        family_ids = list((await self.session.scalars(matching)).all())
        if not family_ids:
            return []
        students: dict[UUID, list[dict[str, str]]] = {family_id: [] for family_id in family_ids}
        families: dict[UUID, dict[str, Any]] = {
            family_id: {"id": str(family_id), "code": code, "guardian": "", "students": []}
            for family_id, code in (
                await self.session.execute(
                    select(Family.id, Family.code).where(
                        Family.school_id == self.school_id, Family.id.in_(family_ids)
                    )
                )
            ).all()
        }
        for family_id, name in (
            await self.session.execute(
                select(Guardian.family_id, Guardian.name).where(
                    Guardian.school_id == self.school_id, Guardian.family_id.in_(family_ids)
                )
            )
        ).all():
            families[family_id]["guardian"] = name
        for family_id, code, name in (
            await self.session.execute(
                select(Student.family_id, Student.code, Student.name)
                .where(Student.school_id == self.school_id, Student.family_id.in_(family_ids))
                .order_by(Student.code)
            )
        ).all():
            students[family_id].append({"code": code, "name": name})
        for family_id, family in families.items():
            family["students"] = students[family_id]
        return sorted(families.values(), key=lambda family: str(family["code"]))

    async def family_students(self, family_id: UUID) -> list[tuple[UUID, str]]:
        result = await self.session.execute(
            select(Student.id, Student.code)
            .where(Student.school_id == self.school_id, Student.family_id == family_id)
            .order_by(Student.code)
        )
        return [(student_id, code) for student_id, code in result.all()]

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

    async def reconciliation_counts(self) -> dict[str, int]:
        result = await self.session.execute(
            select(Match.state, func.count(Match.id))
            .where(
                Match.school_id == self.school_id,
                Match.state.in_(("MATCHED_AUTO", "MATCHED_MANUAL")),
            )
            .group_by(Match.state)
        )
        counts = dict(result.tuples().all())
        return {
            "automatic": counts.get("MATCHED_AUTO", 0),
            "manual": counts.get("MATCHED_MANUAL", 0),
        }

    async def movements_for_reference(self, bank: str, reference: str) -> list[BankMovement]:
        result = await self.session.scalars(
            select(BankMovement)
            .where(
                BankMovement.school_id == self.school_id,
                BankMovement.bank == bank,
                func.upper(func.regexp_replace(BankMovement.reference, r"[\s.\-]", "", "g"))
                == reference_key(reference),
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
        # Los ajustes (descuento por pronto pago) también reducen el saldo del cargo.
        adjusted = (
            select(
                ChargeAdjustment.charge_id,
                func.sum(ChargeAdjustment.amount).label("adjusted"),
            )
            .where(ChargeAdjustment.school_id == self.school_id)
            .group_by(ChargeAdjustment.charge_id)
            .subquery()
        )
        settled = func.coalesce(allocated.c.allocated, 0) + func.coalesce(adjusted.c.adjusted, 0)
        result = await self.session.execute(
            select(Charge, (Charge.amount - settled))
            .join(Student, Student.id == Charge.student_id)
            .outerjoin(allocated, allocated.c.charge_id == Charge.id)
            .outerjoin(adjusted, adjusted.c.charge_id == Charge.id)
            .where(
                Charge.school_id == self.school_id,
                Student.school_id == self.school_id,
                Student.family_id == family_id,
                Charge.amount > settled,
            )
            .order_by(Charge.due_date, Charge.id)
        )
        return [(charge, Decimal(balance)) for charge, balance in result.all()]

    async def charges_in_current_plans(self, family_id: UUID, as_of: date) -> set[UUID]:
        """Cargos cubiertos por un plan de pago aprobado (no cuentan como mora para el descuento).

        Las cuotas no cambian de estado al pagarse, así que no se puede saber aquí si el plan
        va al día; mientras el plan siga APPROVED, sus cargos quedan exentos.
        """
        result = await self.session.scalars(
            select(PaymentPlanCharge.charge_id)
            .join(PaymentPlan, PaymentPlan.id == PaymentPlanCharge.plan_id)
            .where(
                PaymentPlanCharge.school_id == self.school_id,
                PaymentPlan.school_id == self.school_id,
                PaymentPlan.family_id == family_id,
                PaymentPlan.state == "APPROVED",
            )
        )
        return set(result.all())

    async def overdue_charge_ids_as_of(self, family_id: UUID, as_of: date) -> set[UUID]:
        """Cargos de la familia vencidos y con saldo a la fecha de corte."""
        result = await self.session.execute(
            text("""
                SELECT v.id FROM charge_balance_as_of(:school, :as_of) v
                JOIN student s ON s.id = v.student_id AND s.school_id = v.school_id
                WHERE s.family_id = :family AND v.due_date < :as_of AND v.balance > 0
            """),
            {"school": self.school_id, "as_of": as_of, "family": family_id},
        )
        return {cast(UUID, row[0]) for row in result.all()}

    async def adjustment_exists(self, charge_id: UUID, kind: str) -> bool:
        found = await self.session.scalar(
            select(ChargeAdjustment.id).where(
                ChargeAdjustment.school_id == self.school_id,
                ChargeAdjustment.charge_id == charge_id,
                ChargeAdjustment.kind == kind,
            )
        )
        return found is not None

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

    async def review_count(self) -> int:
        count = await self.session.scalar(
            select(func.count(Receipt.id)).where(
                Receipt.school_id == self.school_id, Receipt.state == "NEEDS_REVIEW"
            )
        )
        return count or 0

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

    async def statements(self, limit: int = 100) -> list[BankStatement]:
        result = await self.session.scalars(
            select(BankStatement)
            .where(BankStatement.school_id == self.school_id)
            .order_by(BankStatement.created_at.desc())
            .limit(limit)
        )
        return list(result.all())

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
        payload: dict[str, object] | None = None,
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
                payload=payload or {},
            )
        )

    def event(self, type_: str, payload: dict[str, str]) -> None:
        self.session.add(OutboxEvent(school_id=self.school_id, type=type_, payload=payload))

    async def plan(self, plan_id: UUID) -> PaymentPlan | None:
        return await self.session.scalar(
            select(PaymentPlan)
            .where(PaymentPlan.school_id == self.school_id, PaymentPlan.id == plan_id)
            .with_for_update()
        )

    async def plan_charges(self, plan_id: UUID) -> list[PaymentPlanCharge]:
        result = await self.session.scalars(
            select(PaymentPlanCharge).where(
                PaymentPlanCharge.school_id == self.school_id,
                PaymentPlanCharge.plan_id == plan_id,
            )
        )
        return list(result.all())

    async def plans_by_state(self, state: str, limit: int = 100) -> list[PaymentPlan]:
        result = await self.session.scalars(
            select(PaymentPlan)
            .where(PaymentPlan.school_id == self.school_id, PaymentPlan.state == state)
            .order_by(PaymentPlan.created_at.desc())
            .limit(limit)
        )
        return list(result.all())

    async def open_plan(self, family_id: UUID) -> PaymentPlan | None:
        return await self.session.scalar(
            select(PaymentPlan)
            .where(
                PaymentPlan.school_id == self.school_id,
                PaymentPlan.family_id == family_id,
                PaymentPlan.state.in_(("SUGGESTED", "ACCEPTED_BY_GUARDIAN", "APPROVED")),
            )
            .limit(1)
        )

    async def family_plans(self, family_id: UUID) -> list[PaymentPlan]:
        result = await self.session.scalars(
            select(PaymentPlan)
            .where(PaymentPlan.school_id == self.school_id, PaymentPlan.family_id == family_id)
            .order_by(PaymentPlan.created_at.desc())
        )
        return list(result.all())

    async def promises(self, family_id: UUID) -> list[Promise]:
        result = await self.session.scalars(
            select(Promise)
            .where(Promise.school_id == self.school_id, Promise.family_id == family_id)
            .order_by(Promise.due_date)
        )
        return list(result.all())

    async def pending_promises(self, family_id: UUID) -> list[Promise]:
        result = await self.session.scalars(
            select(Promise)
            .where(
                Promise.school_id == self.school_id,
                Promise.family_id == family_id,
                Promise.state == "PENDING",
            )
            .with_for_update()
        )
        return list(result.all())

    async def payment_sum_since(self, family_id: UUID, start: date, end: date) -> Decimal:
        result = await self.session.scalar(
            select(func.coalesce(func.sum(Payment.amount), 0))
            .join(BankMovement, BankMovement.id == Payment.bank_movement_id)
            .where(
                Payment.school_id == self.school_id,
                BankMovement.school_id == self.school_id,
                Payment.family_id == family_id,
                BankMovement.date >= start,
                BankMovement.date <= end,
            )
        )
        return Decimal(result or 0)

    async def installments(self, plan_id: UUID) -> list[Installment]:
        result = await self.session.scalars(
            select(Installment)
            .where(Installment.school_id == self.school_id, Installment.plan_id == plan_id)
            .order_by(Installment.due_date)
        )
        return list(result.all())

    async def notification_emails(self, payload: dict[str, str]) -> list[str]:
        family_id: UUID | None = None
        if "receipt_id" in payload:
            receipt = await self.receipt(UUID(payload["receipt_id"]))
            family_id = receipt.family_id if receipt else None
        elif "plan_id" in payload:
            plan = await self.plan(UUID(payload["plan_id"]))
            family_id = plan.family_id if plan else None
        elif "family_id" in payload:
            family_id = UUID(payload["family_id"])
        if family_id is None:
            return []
        emails = await self.session.scalars(
            select(Guardian.email).where(
                Guardian.school_id == self.school_id,
                Guardian.family_id == family_id,
                Guardian.email.is_not(None),
            )
        )
        return [email for email in emails.all() if email]

    async def payload_family(self, payload: dict[str, str]) -> UUID | None:
        if "family_id" in payload:
            return UUID(payload["family_id"])
        if "receipt_id" in payload:
            receipt = await self.receipt(UUID(payload["receipt_id"]))
            return receipt.family_id if receipt else None
        if "plan_id" in payload:
            plan = await self.session.scalar(
                select(PaymentPlan).where(
                    PaymentPlan.school_id == self.school_id,
                    PaymentPlan.id == UUID(payload["plan_id"]),
                )
            )
            return plan.family_id if plan else None
        return None

    async def guardian_by_code(self, code: str) -> Guardian | None:
        return await self.session.scalar(
            select(Guardian).where(Guardian.school_id == self.school_id, Guardian.code == code)
        )

    async def reserve_chat_budget(self, limit: Decimal) -> bool:
        day = today_guayaquil()
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"chat:{self.school_id}:{day.isoformat()}"},
        )
        usage = await self.session.scalar(
            select(ApiUsage)
            .where(ApiUsage.school_id == self.school_id, ApiUsage.day == day)
            .with_for_update()
        )
        reserve = Decimal("0.002000")
        if usage is None:
            if reserve > limit:
                return False
            usage = ApiUsage(school_id=self.school_id, day=day, reserved_usd=reserve, requests=1)
            self.session.add(usage)
        else:
            if usage.reserved_usd + reserve > limit:
                return False
            usage.reserved_usd += reserve
            usage.requests += 1
        return True

    async def idempotency(self, route: str, key: str) -> dict[str, Any] | None:
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"idem:{self.school_id}:{key}"},
        )
        record = await self.session.scalar(
            select(IdempotencyRecord).where(
                IdempotencyRecord.school_id == self.school_id, IdempotencyRecord.key == key
            )
        )
        if record is None:
            return None
        if record.route != route:
            raise AppError(409, "IDEMPOTENCY_KEY_REUSED", "Clave usada en otra operación")
        return record.response

    def record_idempotency(self, route: str, key: str, response: dict[str, Any]) -> None:
        self.session.add(
            IdempotencyRecord(school_id=self.school_id, route=route, key=key, response=response)
        )

    async def outbox_counts(self) -> dict[str, int]:
        result = await self.session.execute(
            select(OutboxEvent.state, func.count(OutboxEvent.id))
            .where(OutboxEvent.school_id == self.school_id)
            .group_by(OutboxEvent.state)
        )
        return {state: int(count) for state, count in result.all()}

    async def outbox_event(self, event_id: UUID) -> OutboxEvent | None:
        return await self.session.scalar(
            select(OutboxEvent)
            .where(OutboxEvent.school_id == self.school_id, OutboxEvent.id == event_id)
            .with_for_update()
        )

    async def expired_receipt_files(self, cutoff: datetime) -> list[str]:
        result = await self.session.scalars(
            select(Receipt.file_path).where(
                Receipt.school_id == self.school_id,
                Receipt.state.in_(("MATCHED", "REJECTED")),
                Receipt.updated_at < cutoff,
            )
        )
        return list(result.all())

    async def families_with_codes(self) -> list[tuple[UUID, str]]:
        result = await self.session.execute(
            select(Family.id, Family.code)
            .where(Family.school_id == self.school_id)
            .order_by(Family.code)
        )
        return [(family_id, code) for family_id, code in result.all()]

    async def family_ids(self) -> list[UUID]:
        result = await self.session.scalars(
            select(Family.id).where(Family.school_id == self.school_id)
        )
        return list(result.all())

    async def risk_inputs(
        self, family_id: UUID, as_of: date
    ) -> tuple[tuple[ChargeHistory, ...], date | None, int]:
        charge_rows = await self.session.execute(
            select(Charge.id, Charge.amount, Charge.due_date)
            .join(Student, Student.id == Charge.student_id)
            .where(
                Charge.school_id == self.school_id,
                Student.school_id == self.school_id,
                Student.family_id == family_id,
                Charge.due_date <= as_of,
            )
        )
        allocations = await self.session.execute(
            select(PaymentAllocation.charge_id, PaymentAllocation.amount, BankMovement.date)
            .join(Payment, Payment.id == PaymentAllocation.payment_id)
            .join(BankMovement, BankMovement.id == Payment.bank_movement_id)
            .where(
                PaymentAllocation.school_id == self.school_id,
                Payment.school_id == self.school_id,
                BankMovement.school_id == self.school_id,
                Payment.family_id == family_id,
                BankMovement.date <= as_of,
            )
        )
        allocated_by_charge: dict[UUID, list[tuple[Decimal, date]]] = {}
        for charge_id, amount, payment_date in allocations.all():
            allocated_by_charge.setdefault(charge_id, []).append((amount, payment_date))
        # Un cargo saldado con descuento por pronto pago cuenta como pagado completo:
        # el monto que se exige es el original menos los ajustes vigentes a la fecha.
        adjustments = await self.session.execute(
            select(ChargeAdjustment.charge_id, func.sum(ChargeAdjustment.amount))
            .where(
                ChargeAdjustment.school_id == self.school_id,
                ChargeAdjustment.effective_date <= as_of,
            )
            .group_by(ChargeAdjustment.charge_id)
        )
        adjusted_by_charge = {charge_id: Decimal(total) for charge_id, total in adjustments.all()}
        histories = tuple(
            ChargeHistory(
                amount - adjusted_by_charge.get(charge_id, Decimal("0.00")),
                due_date,
                tuple(allocated_by_charge.get(charge_id, [])),
            )
            for charge_id, amount, due_date in charge_rows.all()
        )
        last_payment = await self.session.scalar(
            select(func.max(BankMovement.date))
            .join(Payment, Payment.bank_movement_id == BankMovement.id)
            .where(
                BankMovement.school_id == self.school_id,
                Payment.school_id == self.school_id,
                Payment.family_id == family_id,
                BankMovement.date <= as_of,
            )
        )
        count = await self.session.scalar(
            select(func.count(Student.id)).where(
                Student.school_id == self.school_id, Student.family_id == family_id
            )
        )
        return histories, last_payment, int(count or 0)

    async def ml_history_rows(
        self, as_of: date
    ) -> list[tuple[str, str, str, Decimal, Decimal, date | None]]:
        """Por cargo vencido a la fecha de corte: familia, estudiante, periodo, monto,
        monto asignado con pagos hasta la fecha de corte y fecha del último pago."""
        result = await self.session.execute(
            text("""
                SELECT f.code, s.code, c.period, c.amount,
                       COALESCE(SUM(pa.amount) FILTER (WHERE m.date <= :as_of), 0)
                         + COALESCE(MAX(j.adjusted), 0),
                       MAX(m.date) FILTER (WHERE m.date <= :as_of)
                FROM charge c
                JOIN student s ON s.id = c.student_id AND s.school_id = c.school_id
                JOIN family f ON f.id = s.family_id AND f.school_id = s.school_id
                LEFT JOIN (
                    SELECT charge_id, SUM(amount) AS adjusted FROM charge_adjustment
                    WHERE school_id = :school AND effective_date <= :as_of
                    GROUP BY charge_id
                ) j ON j.charge_id = c.id
                LEFT JOIN payment_allocation pa
                  ON pa.charge_id = c.id AND pa.school_id = c.school_id
                LEFT JOIN payment p ON p.id = pa.payment_id AND p.school_id = pa.school_id
                LEFT JOIN bank_movement m
                  ON m.id = p.bank_movement_id AND m.school_id = p.school_id
                WHERE c.school_id = :school AND c.due_date <= :as_of AND c.concept = 'PENSION'
                GROUP BY f.code, s.code, c.period, c.amount
                ORDER BY f.code, s.code, c.period
            """),
            {"school": self.school_id, "as_of": as_of},
        )
        return [
            (str(a), str(b), str(c), Decimal(str(d)), Decimal(str(e)), cast(date | None, f))
            for a, b, c, d, e, f in result.all()
        ]

    async def broken_promise_months(self, as_of: date) -> list[tuple[str, str]]:
        result = await self.session.execute(
            text("""
                SELECT f.code, to_char(p.due_date, 'YYYY-MM') FROM promise p
                JOIN family f ON f.id = p.family_id AND f.school_id = p.school_id
                WHERE p.school_id = :school AND p.state = 'INCUMPLIDA' AND p.due_date <= :as_of
            """),
            {"school": self.school_id, "as_of": as_of},
        )
        return [(str(code), str(month)) for code, month in result.all()]

    async def family_by_code(self, code: str) -> Family | None:
        return await self.session.scalar(
            select(Family).where(Family.school_id == self.school_id, Family.code == code)
        )

    async def active_blocks(self, family_id: UUID) -> list[ServiceBlock]:
        result = await self.session.scalars(
            select(ServiceBlock)
            .where(
                ServiceBlock.school_id == self.school_id,
                ServiceBlock.family_id == family_id,
                ServiceBlock.state == "BLOCKED",
            )
            .with_for_update()
        )
        return list(result.all())

    async def family_blocks(self, family_id: UUID) -> list[ServiceBlock]:
        result = await self.session.scalars(
            select(ServiceBlock)
            .where(ServiceBlock.school_id == self.school_id, ServiceBlock.family_id == family_id)
            .order_by(ServiceBlock.created_at.desc())
        )
        return list(result.all())

    async def blocked_family_ids(self) -> list[UUID]:
        result = await self.session.scalars(
            select(ServiceBlock.family_id)
            .where(ServiceBlock.school_id == self.school_id, ServiceBlock.state == "BLOCKED")
            .distinct()
        )
        return list(result.all())

    async def contact_exists(self, family_id: UUID, kind: str, period: str) -> bool:
        found = await self.session.scalar(
            select(ContactLog.id).where(
                ContactLog.school_id == self.school_id,
                ContactLog.family_id == family_id,
                ContactLog.kind == kind,
                ContactLog.period == period,
            )
        )
        return found is not None

    async def last_contact_at(self, family_id: UUID) -> datetime | None:
        return await self.session.scalar(
            select(func.max(ContactLog.created_at)).where(
                ContactLog.school_id == self.school_id,
                ContactLog.family_id == family_id,
                ContactLog.kind.in_(("PREVENTIVE_REMINDER", "PLAN_OFFER", "RISK_ALERT")),
            )
        )

    async def contacts(self, family_id: UUID | None, limit: int = 100) -> list[ContactLog]:
        statement = select(ContactLog).where(ContactLog.school_id == self.school_id)
        if family_id is not None:
            statement = statement.where(ContactLog.family_id == family_id)
        result = await self.session.scalars(
            statement.order_by(ContactLog.created_at.desc()).limit(limit)
        )
        return list(result.all())

    async def latest_risks(self) -> dict[UUID, RiskAssessment]:
        latest = (
            select(RiskAssessment.family_id, func.max(RiskAssessment.calculated_at).label("at"))
            .where(RiskAssessment.school_id == self.school_id)
            .group_by(RiskAssessment.family_id)
            .subquery()
        )
        result = await self.session.scalars(
            select(RiskAssessment).join(
                latest,
                (RiskAssessment.family_id == latest.c.family_id)
                & (RiskAssessment.calculated_at == latest.c.at),
            )
        )
        return {item.family_id: item for item in result.all()}

    async def latest_risk(self, family_id: UUID) -> RiskAssessment | None:
        return await self.session.scalar(
            select(RiskAssessment)
            .where(
                RiskAssessment.school_id == self.school_id, RiskAssessment.family_id == family_id
            )
            .order_by(RiskAssessment.calculated_at.desc())
            .limit(1)
        )

    async def risk_history(self, family_id: UUID) -> list[RiskAssessment]:
        result = await self.session.scalars(
            select(RiskAssessment)
            .where(
                RiskAssessment.school_id == self.school_id, RiskAssessment.family_id == family_id
            )
            .order_by(RiskAssessment.calculated_at.desc())
        )
        return list(result.all())

    async def top_risk(self, limit: int) -> list[RiskAssessment]:
        latest = (
            select(
                RiskAssessment.family_id,
                func.max(RiskAssessment.calculated_at).label("latest_at"),
            )
            .where(RiskAssessment.school_id == self.school_id)
            .group_by(RiskAssessment.family_id)
            .subquery()
        )
        result = await self.session.scalars(
            select(RiskAssessment)
            .join(
                latest,
                (RiskAssessment.family_id == latest.c.family_id)
                & (RiskAssessment.calculated_at == latest.c.latest_at),
            )
            .where(RiskAssessment.school_id == self.school_id)
            .order_by(RiskAssessment.score.desc())
            .limit(limit)
        )
        return list(result.all())
