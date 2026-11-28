"""Casos de uso del descuento por pronto pago (configuración y cotización)."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.domain.early_payment import (
    EarlyPaymentPolicy,
    EarlyPaymentQuote,
    next_due_charges,
    quote_early_payment,
)
from app.models.tables import Charge, SchoolSettings
from app.repositories.store import Store
from app.schemas.early_payment import EarlyPaymentSettings


def policy_from_settings(settings: SchoolSettings) -> EarlyPaymentPolicy:
    return EarlyPaymentPolicy(
        enabled=bool(settings.early_payment_enabled),
        discount_pct=Decimal(settings.early_payment_discount_pct),
        days_before_due=int(settings.early_payment_days_before_due),
        concepts=tuple(settings.early_payment_concepts or ()),
        require_no_overdue=bool(settings.early_payment_require_no_overdue),
        auto_reconcile=bool(settings.early_payment_auto_reconcile),
    )


def settings_view(settings: SchoolSettings) -> dict[str, Any]:
    policy = policy_from_settings(settings)
    return {
        "enabled": policy.enabled,
        "discount_pct": str(policy.discount_pct),
        "days_before_due": policy.days_before_due,
        "concepts": list(policy.concepts),
        "require_no_overdue": policy.require_no_overdue,
        "auto_reconcile": policy.auto_reconcile,
    }


def quote_view(quote: EarlyPaymentQuote) -> dict[str, object]:
    return {
        "eligible": quote.eligible,
        "reason_code": quote.reason_code,
        "discount_pct": str(quote.discount_pct),
        "discount_usd": str(quote.discount_amount),
        "net_usd": str(quote.net_amount),
        "cutoff_date": quote.cutoff_date.isoformat(),
    }


async def quotes_for_charges(
    store: Store,
    family_id: UUID,
    as_of: date,
    charges: list[tuple[Charge, Decimal]] | None = None,
) -> dict[UUID, EarlyPaymentQuote]:
    """Cotiza cada cargo abierto de la familia a la fecha dada (la del banco al conciliar)."""
    policy = policy_from_settings(await store.settings())
    open_charges = charges if charges is not None else await store.open_charges(family_id)
    # La mora se evalúa a la fecha del pago (pagos con movimiento bancario hasta esa fecha):
    # pagar después la deuda vieja no habilita el descuento de un pago anterior.
    has_overdue = False
    if policy.require_no_overdue:
        overdue = await store.overdue_charge_ids_as_of(family_id, as_of)
        if overdue:
            has_overdue = bool(overdue - await store.charges_in_current_plans(family_id, as_of))
    # Las pensiones futuras suelen tener el mismo monto: solo el próximo vencimiento de cada
    # estudiante puede cotizarse, para que el pago cuadre con un único cargo.
    next_ids = next_due_charges(
        ((c.id, c.student_id, c.concept, c.due_date) for c, _ in open_charges),
        as_of,
        policy.concepts,
    )
    return {
        charge.id: quote_early_payment(
            Decimal(charge.amount),
            balance,
            charge.due_date,
            charge.concept,
            as_of,
            has_overdue,
            policy,
            is_next_charge=charge.id in next_ids,
        )
        for charge, balance in open_charges
    }


async def get_settings_view(session: AsyncSession, school_id: UUID) -> dict[str, Any]:
    store = Store(session, school_id)
    async with session.begin():
        return settings_view(await store.settings())


async def update_settings(
    session: AsyncSession,
    school_id: UUID,
    data: EarlyPaymentSettings,
    actor: str,
    idempotency_key: str | None,
) -> dict[str, Any]:
    if not idempotency_key:
        raise AppError(400, "IDEMPOTENCY_KEY_REQUIRED", "Falta el header Idempotency-Key")
    store = Store(session, school_id)
    async with session.begin():
        saved = await store.idempotency("early_payment_settings", idempotency_key)
        if saved:
            return saved
        settings = await store.settings()
        before = settings_view(settings)
        settings.early_payment_enabled = data.enabled
        settings.early_payment_discount_pct = data.discount_pct.quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        settings.early_payment_days_before_due = data.days_before_due
        settings.early_payment_concepts = list(dict.fromkeys(data.concepts))
        settings.early_payment_require_no_overdue = data.require_no_overdue
        settings.early_payment_auto_reconcile = data.auto_reconcile
        await store.flush()
        after = settings_view(settings)
        store.audit(
            "school_settings",
            settings.id,
            "early_payment_updated",
            actor,
            payload={"before": before, "after": after},
        )
        store.record_idempotency("early_payment_settings", idempotency_key, after)
        return after
