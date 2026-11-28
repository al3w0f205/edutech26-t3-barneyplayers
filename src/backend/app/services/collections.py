"""Cobranza preventiva diaria.

1. Recalcula el riesgo de todas las familias con el ML (historial conciliado de la BD).
2. Antes de la mora: recordatorio a familias amarillas/rojas con una pensión por vencer,
   con el borrador y la fecha que sugiere el ML (respetando la política de contacto).
3. Después de la mora: a las familias rojas o con deuda vieja se les prepara un plan según
   su patrón de pago (SUGGESTED). Colecturía lo aprueba; recién entonces se le ofrece.
4. Libera bloqueos de servicios de familias que ya están al día.
"""

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.collections import (
    ContactPolicy,
    can_contact,
    default_reminder,
    needs_plan_offer,
    needs_preventive_reminder,
)
from app.domain.early_payment import format_early_payment_clause
from app.models.tables import ContactLog, OutboxEvent
from app.repositories.collections import CollectionsRepository
from app.repositories.store import Store
from app.services import ml
from app.services.early_payment import quotes_for_charges
from app.services.payment_plans import suggest_plan
from app.services.risk import recompute_school
from app.services.service_blocks import release_orphans


async def run_collections(
    session: AsyncSession,
    school_id: UUID,
    as_of: date,
    window_days: int | None = None,
    dry_run: bool = False,
) -> dict[str, object]:
    store = Store(session, school_id)
    settings = await store.settings()
    policy = ContactPolicy(settings.contact_min_days_between, settings.plan_offer_min_days_overdue)
    window = window_days if window_days is not None else settings.reminder_days_before_due
    if settings.early_payment_enabled and window_days is None:
        # Con pronto pago el aviso debe llegar antes del corte (N días antes del vencimiento).
        window = max(window, settings.early_payment_days_before_due + window)
    await session.rollback()

    risk = (
        {"recomputed": 0, "with_ml": 0}
        if dry_run
        else await recompute_school(session, school_id, as_of)
    )
    levels = {
        family_id: assessment.traffic_light
        for family_id, assessment in (await store.latest_risks()).items()
    }
    repo = CollectionsRepository(session, school_id)
    upcoming = await repo.upcoming_unpaid(as_of, as_of + timedelta(days=window))
    overdue = await repo.overdue_families(as_of)
    await session.rollback()

    reminders: list[dict[str, str]] = []
    skipped = {"verde": 0, "control": 0, "politica": 0, "ya_enviado": 0}
    for family_id, code, period, due, amount in upcoming:
        level = levels.get(family_id)
        if not needs_preventive_reminder(level, False):
            skipped["verde"] += 1
            continue
        action = await ml.family_action(session, school_id, code, as_of)
        await session.rollback()
        if action and action.get("en_grupo_control") is True:
            skipped["control"] += 1
            continue
        message = str(action.get("borrador_mensaje") or "") if action else ""
        if not message:
            message = default_reminder(
                code, f"{amount:.2f}", due, get_settings().school_display_name
            )
        clause = await _early_payment_clause(store, family_id, period, as_of)
        await session.rollback()
        if clause:
            message = f"{message} {clause}"
        sent = await _contact(
            session, school_id, family_id, "PREVENTIVE_REMINDER", period, message,
            "reminder.preventive", as_of, policy, dry_run, skipped,
            str(action.get("modelo_version", "")) if action else None,
        )  # fmt: skip
        if sent:
            reminders.append({"family_code": code, "period": period, "level": level or ""})

    plans: list[dict[str, str]] = []
    for family_id, code, _amount, days in overdue:
        if not needs_plan_offer(levels.get(family_id), days, policy):
            continue
        if dry_run:
            plans.append({"family_code": code, "plan_id": "", "state": "DRY_RUN"})
            continue
        plan = await suggest_plan(
            session, school_id, family_id, "system:collections", f"collections:{code}:{as_of}"
        )
        if plan is not None:
            plans.append({"family_code": code, "plan_id": str(plan.id), "state": plan.state})

    released = 0 if dry_run else await release_orphans(session, school_id)
    return {
        "as_of": as_of.isoformat(),
        "window_days": window,
        "risk": risk,
        "reminders_sent": len(reminders),
        "reminders": reminders,
        "reminders_skipped": skipped,
        "plans_suggested": len(plans),
        "plans": plans,
        "services_unblocked": released,
        "dry_run": dry_run,
    }


async def _early_payment_clause(
    store: Store, family_id: UUID, period: str, as_of: date
) -> str | None:
    """Cláusula con el monto exacto si todos los cargos del periodo tienen el descuento."""
    charges = [item for item in await store.open_charges(family_id) if item[0].period == period]
    if not charges:
        return None
    quotes = await quotes_for_charges(store, family_id, as_of, charges)
    period_quotes = [quotes[charge.id] for charge, _ in charges]
    if not all(quote.eligible for quote in period_quotes):
        return None
    return format_early_payment_clause(
        period,
        min(quote.cutoff_date for quote in period_quotes),
        period_quotes[0].discount_pct,
        sum((quote.net_amount for quote in period_quotes), Decimal("0.00")),
        sum((quote.discount_amount for quote in period_quotes), Decimal("0.00")),
    )


async def _contact(
    session: AsyncSession,
    school_id: UUID,
    family_id: UUID,
    kind: str,
    period: str,
    message: str,
    event_type: str,
    as_of: date,
    policy: ContactPolicy,
    dry_run: bool,
    skipped: dict[str, int],
    model_version: str | None,
) -> bool:
    """Registra el contacto y encola el aviso en la misma transacción (outbox)."""
    store = Store(session, school_id)
    async with session.begin():
        await store.lock("contact", f"{family_id}:{kind}:{period}")
        if await store.contact_exists(family_id, kind, period):
            skipped["ya_enviado"] += 1
            return False
        if not can_contact(await store.last_contact_at(family_id), as_of, policy):
            skipped["politica"] += 1
            return False
        if dry_run:
            return True
        event = OutboxEvent(
            school_id=school_id,
            type=event_type,
            payload={"school_id": str(school_id), "family_id": str(family_id), "message": message},
        )
        store.add(event)
        await store.flush()
        store.add(
            ContactLog(
                school_id=school_id, family_id=family_id, kind=kind, channel="email",
                period=period, message=message, model_version=model_version or None,
                outbox_event_id=event.event_id,
            )
        )  # fmt: skip
        store.audit("family", family_id, f"contact_{kind.lower()}", "system:collections")
        return True
