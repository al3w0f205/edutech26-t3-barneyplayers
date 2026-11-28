from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class IdentityMixin:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ScopedMixin(IdentityMixin):
    school_id: Mapped[UUID] = mapped_column(ForeignKey("school.id"), index=True)


class School(IdentityMixin, Base):
    __tablename__ = "school"
    name: Mapped[str] = mapped_column(String(200), unique=True)


class SchoolSettings(ScopedMixin, Base):
    __tablename__ = "school_settings"
    __table_args__ = (UniqueConstraint("school_id", name="uq_school_settings_school"),)
    max_installments: Mapped[int] = mapped_column(Integer, default=6)
    min_down_payment_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("10.00"))
    due_day: Mapped[int] = mapped_column(Integer, default=10)
    match_tolerance_cents: Mapped[int] = mapped_column(Integer, default=0)
    match_date_tolerance_days: Mapped[int] = mapped_column(Integer, default=3)
    ocr_confidence_threshold: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), default=Decimal("0.85")
    )
    manual_minutes_per_receipt: Mapped[int] = mapped_column(Integer, default=4)
    # Cobranza preventiva (migración 0005)
    reminder_days_before_due: Mapped[int] = mapped_column(Integer, default=5)
    contact_min_days_between: Mapped[int] = mapped_column(Integer, default=7)
    plan_offer_min_days_overdue: Mapped[int] = mapped_column(Integer, default=15)
    # Descuento por pronto pago (migración 0007)
    early_payment_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    early_payment_discount_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("3.00"), server_default="3.00"
    )
    early_payment_days_before_due: Mapped[int] = mapped_column(
        Integer, default=5, server_default="5"
    )
    early_payment_concepts: Mapped[list[str]] = mapped_column(
        JSONB, default=lambda: ["PENSION"], server_default='["PENSION"]'
    )
    early_payment_require_no_overdue: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true"
    )
    early_payment_auto_reconcile: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )


class Family(ScopedMixin, Base):
    __tablename__ = "family"
    __table_args__ = (UniqueConstraint("school_id", "code", name="uq_family_code"),)
    code: Mapped[str] = mapped_column(String(30))


class Guardian(ScopedMixin, Base):
    __tablename__ = "guardian"
    __table_args__ = (UniqueConstraint("school_id", "code", name="uq_guardian_code"),)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("family.id"), index=True)
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(200), default="")
    email: Mapped[str | None] = mapped_column(String(250))


class Student(ScopedMixin, Base):
    __tablename__ = "student"
    __table_args__ = (UniqueConstraint("school_id", "code", name="uq_student_code"),)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("family.id"), index=True)
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(200), default="")


class Charge(ScopedMixin, Base):
    __tablename__ = "charge"
    __table_args__ = (
        CheckConstraint("amount >= 0", name="ck_charge_amount_nonnegative"),
        Index("ix_charge_school_due", "school_id", "due_date"),
    )
    student_id: Mapped[UUID] = mapped_column(ForeignKey("student.id"), index=True)
    concept: Mapped[str] = mapped_column(String(30))
    period: Mapped[str] = mapped_column(String(10))
    due_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class BankStatement(ScopedMixin, Base):
    __tablename__ = "bank_statement"
    __table_args__ = (UniqueConstraint("school_id", "file_sha256", name="uq_statement_file"),)
    bank: Mapped[str] = mapped_column(String(100), default="MIXED")
    file_sha256: Mapped[str] = mapped_column(String(64))
    parser_name: Mapped[str] = mapped_column(String(50), default="canonico")
    parser_version: Mapped[str] = mapped_column(String(30), default="synthetic-1")
    date_from: Mapped[date | None] = mapped_column(Date)
    date_to: Mapped[date | None] = mapped_column(Date)


class BankMovement(ScopedMixin, Base):
    __tablename__ = "bank_movement"
    __table_args__ = (
        UniqueConstraint(
            "school_id", "bank", "reference", "date", "amount", name="uq_movement_key"
        ),
        Index("ix_movement_school_reference", "school_id", "reference"),
    )
    statement_id: Mapped[UUID] = mapped_column(ForeignKey("bank_statement.id"), index=True)
    bank: Mapped[str] = mapped_column(String(100))
    reference: Mapped[str] = mapped_column(String(100))
    date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    description: Mapped[str] = mapped_column(Text, default="")
    sender: Mapped[str | None] = mapped_column(String(200))
    raw: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class Receipt(ScopedMixin, Base):
    __tablename__ = "receipt"
    __table_args__ = (UniqueConstraint("school_id", "file_sha256", name="uq_receipt_file"),)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("family.id"), index=True)
    file_sha256: Mapped[str] = mapped_column(String(64))
    file_path: Mapped[str] = mapped_column(Text)
    mime_type: Mapped[str] = mapped_column(String(50))
    state: Mapped[str] = mapped_column(String(30), default="RECEIVED", index=True)
    source: Mapped[str] = mapped_column(String(30), default="web")
    # Copia de compatibilidad; la relación normalizada está en receipt_student (0005).
    student_codes: Mapped[list[str]] = mapped_column(JSONB, default=list)
    fraud_score: Mapped[int | None] = mapped_column(Integer)
    fraud_reasons: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)


class ReceiptStudent(Base):
    __tablename__ = "receipt_student"
    school_id: Mapped[UUID] = mapped_column(ForeignKey("school.id"), index=True)
    receipt_id: Mapped[UUID] = mapped_column(ForeignKey("receipt.id"), primary_key=True)
    student_id: Mapped[UUID] = mapped_column(ForeignKey("student.id"), primary_key=True)


class ReceiptExtraction(ScopedMixin, Base):
    __tablename__ = "receipt_extraction"
    receipt_id: Mapped[UUID] = mapped_column(ForeignKey("receipt.id"), index=True)
    provider: Mapped[str] = mapped_column(String(50), default="n8n")
    model: Mapped[str] = mapped_column(String(100), default="unknown")
    prompt_version: Mapped[str] = mapped_column(String(30), default="v1")
    fields: Mapped[dict[str, Any]] = mapped_column(JSONB)
    confidence: Mapped[Decimal] = mapped_column(Numeric(3, 2))
    tokens: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    latency_ms: Mapped[int | None] = mapped_column(Integer)


class Match(ScopedMixin, Base):
    __tablename__ = "match"
    __table_args__ = (UniqueConstraint("school_id", "receipt_id", name="uq_match_receipt"),)
    receipt_id: Mapped[UUID] = mapped_column(ForeignKey("receipt.id"), index=True)
    bank_movement_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("bank_movement.id"), index=True
    )
    state: Mapped[str] = mapped_column(String(30))
    reasons: Mapped[list[str]] = mapped_column(JSONB, default=list)


class Payment(ScopedMixin, Base):
    __tablename__ = "payment"
    __table_args__ = (
        UniqueConstraint("school_id", "bank_movement_id", name="uq_payment_movement"),
        CheckConstraint("amount > 0", name="ck_payment_amount_positive"),
    )
    bank_movement_id: Mapped[UUID] = mapped_column(ForeignKey("bank_movement.id"), index=True)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("family.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class PaymentAllocation(ScopedMixin, Base):
    __tablename__ = "payment_allocation"
    payment_id: Mapped[UUID] = mapped_column(ForeignKey("payment.id"), index=True)
    charge_id: Mapped[UUID] = mapped_column(ForeignKey("charge.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class ChargeAdjustment(ScopedMixin, Base):
    """Ajuste append-only que reduce el saldo de un cargo sin tocar su monto (0007).

    Hoy solo existe el descuento por pronto pago: una nota de crédito interna atada al pago.
    """

    __tablename__ = "charge_adjustment"
    __table_args__ = (
        UniqueConstraint("school_id", "charge_id", "kind", name="uq_charge_adjustment_kind"),
        CheckConstraint("amount > 0", name="ck_charge_adjustment_positive"),
    )
    charge_id: Mapped[UUID] = mapped_column(ForeignKey("charge.id"), index=True)
    payment_id: Mapped[UUID | None] = mapped_column(ForeignKey("payment.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    effective_date: Mapped[date] = mapped_column(Date)
    rule_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    reason: Mapped[str] = mapped_column(Text, default="")
    actor: Mapped[str] = mapped_column(String(100))


class PaymentPlan(ScopedMixin, Base):
    __tablename__ = "payment_plan"
    family_id: Mapped[UUID] = mapped_column(ForeignKey("family.id"), index=True)
    state: Mapped[str] = mapped_column(String(30), default="PROPOSED")
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # Origen (GUARDIAN | ML | MANUAL) y justificación del plan recomendado (0005)
    source: Mapped[str] = mapped_column(String(20), default="GUARDIAN")
    rationale: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class Installment(ScopedMixin, Base):
    __tablename__ = "installment"
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("payment_plan.id"), index=True)
    due_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    state: Mapped[str] = mapped_column(String(30), default="PENDING")


class PaymentPlanCharge(Base):
    """Cargos vencidos que cubre un plan y cuánto de cada uno (0005)."""

    __tablename__ = "payment_plan_charge"
    school_id: Mapped[UUID] = mapped_column(ForeignKey("school.id"), index=True)
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("payment_plan.id"), primary_key=True)
    charge_id: Mapped[UUID] = mapped_column(ForeignKey("charge.id"), primary_key=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class Promise(ScopedMixin, Base):
    __tablename__ = "promise"
    family_id: Mapped[UUID] = mapped_column(ForeignKey("family.id"), index=True)
    plan_id: Mapped[UUID | None] = mapped_column(ForeignKey("payment_plan.id"))
    due_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    state: Mapped[str] = mapped_column(String(30), default="PENDING")


class RiskAssessment(ScopedMixin, Base):
    __tablename__ = "risk_assessment"
    family_id: Mapped[UUID] = mapped_column(ForeignKey("family.id"), index=True)
    score: Mapped[int] = mapped_column(Integer)
    traffic_light: Mapped[str] = mapped_column(String(10))
    model_version: Mapped[str] = mapped_column(String(50))
    features: Mapped[dict[str, Any]] = mapped_column(JSONB)
    reasons: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ContactLog(ScopedMixin, Base):
    """Cada contacto de cobranza enviado a una familia (política de contacto, LODC art. 49)."""

    __tablename__ = "contact_log"
    family_id: Mapped[UUID] = mapped_column(ForeignKey("family.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    channel: Mapped[str] = mapped_column(String(20))
    period: Mapped[str] = mapped_column(String(10))
    message: Mapped[str] = mapped_column(Text, default="")
    model_version: Mapped[str | None] = mapped_column(String(50))
    outbox_event_id: Mapped[UUID | None] = mapped_column()


class ServiceBlock(ScopedMixin, Base):
    """Bloqueo de un servicio NO académico (transporte, comedor, extracurricular)."""

    __tablename__ = "service_block"
    family_id: Mapped[UUID] = mapped_column(ForeignKey("family.id"), index=True)
    student_id: Mapped[UUID | None] = mapped_column(ForeignKey("student.id"))
    service: Mapped[str] = mapped_column(String(30))
    state: Mapped[str] = mapped_column(String(20), default="BLOCKED")
    reason: Mapped[str] = mapped_column(Text, default="")
    unblocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditEvent(ScopedMixin, Base):
    __tablename__ = "audit_event"
    entity: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[UUID] = mapped_column(index=True)
    action: Mapped[str] = mapped_column(String(50))
    old_state: Mapped[str | None] = mapped_column(String(50))
    new_state: Mapped[str | None] = mapped_column(String(50))
    actor: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class OutboxEvent(ScopedMixin, Base):
    __tablename__ = "outbox_event"
    __table_args__ = (UniqueConstraint("event_id", name="uq_outbox_event_id"),)
    event_id: Mapped[UUID] = mapped_column(default=uuid4)
    type: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    state: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AppUser(ScopedMixin, Base):
    __tablename__ = "app_user"
    __table_args__ = (UniqueConstraint("school_id", "email", name="uq_user_email"),)
    email: Mapped[str] = mapped_column(String(250))
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(20))
    disabled: Mapped[bool] = mapped_column(default=False, server_default="false")


class GuardianAccessToken(ScopedMixin, Base):
    __tablename__ = "guardian_access_token"
    guardian_id: Mapped[UUID] = mapped_column(ForeignKey("guardian.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ChatIdentity(ScopedMixin, Base):
    __tablename__ = "chat_identity"
    __table_args__ = (UniqueConstraint("school_id", "channel", "chat_id", name="uq_chat_identity"),)
    channel: Mapped[str] = mapped_column(String(40))
    chat_id: Mapped[str] = mapped_column(String(200))
    guardian_id: Mapped[UUID | None] = mapped_column(ForeignKey("guardian.id"))
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("app_user.id"))
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class IdempotencyRecord(ScopedMixin, Base):
    __tablename__ = "idempotency_record"
    __table_args__ = (UniqueConstraint("school_id", "key", name="uq_idempotency_key"),)
    key: Mapped[str] = mapped_column(String(200))
    route: Mapped[str] = mapped_column(String(200))
    response: Mapped[dict[str, Any]] = mapped_column(JSONB)


class ApiUsage(ScopedMixin, Base):
    __tablename__ = "api_usage"
    __table_args__ = (UniqueConstraint("school_id", "day", name="uq_api_usage_day"),)
    day: Mapped[date] = mapped_column(Date)
    reserved_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), default=Decimal("0"))
    requests: Mapped[int] = mapped_column(Integer, default=0)
