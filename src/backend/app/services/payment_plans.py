from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.time import today_guayaquil
from app.domain.payment_plans import PlanOption, PlanRules, simulate_plans
from app.models.tables import Installment, PaymentPlan
from app.repositories.store import Store


async def options(
    session: AsyncSession, school_id: UUID, family_id: UUID
) -> tuple[PlanOption, ...]:
    store = Store(session, school_id)
    if await store.family(family_id) is None:
        raise AppError(404, "FAMILY_NOT_FOUND", "Familia no encontrada")
    _, overdue = await store.family_balance(family_id)
    settings = await store.settings()
    return simulate_plans(
        overdue,
        today_guayaquil(),
        PlanRules(settings.max_installments, settings.min_down_payment_pct, settings.due_day),
    )


async def create_plan(
    session: AsyncSession,
    school_id: UUID,
    family_id: UUID,
    installment_count: int,
    actor: str,
    idempotency_key: str | None = None,
) -> PaymentPlan:
    store = Store(session, school_id)
    async with session.begin():
        if idempotency_key:
            saved = await store.idempotency("create_plan", idempotency_key)
            if saved:
                previous = await store.plan(UUID(saved["plan_id"]))
                if previous is not None:
                    return previous
        available = await options(session, school_id, family_id)
        chosen = next((p for p in available if len(p.installments) == installment_count), None)
        if chosen is None:
            raise AppError(400, "PLAN_OPTION_INVALID", "Opción de plan inválida")
        plan = PaymentPlan(
            school_id=school_id,
            family_id=family_id,
            state="ACCEPTED_BY_GUARDIAN",
            total=chosen.total,
        )
        store.add(plan)
        await store.flush()
        for part in chosen.installments:
            store.add(
                Installment(
                    school_id=school_id,
                    plan_id=plan.id,
                    due_date=part.due_date,
                    amount=part.amount,
                    state="PENDING",
                )
            )
        store.audit("payment_plan", plan.id, "created", actor, None, plan.state)
        store.event("payment_plan.proposed", {"school_id": str(school_id), "plan_id": str(plan.id)})
        if idempotency_key:
            store.record_idempotency("create_plan", idempotency_key, {"plan_id": str(plan.id)})
        return plan


async def decide_plan(
    session: AsyncSession,
    school_id: UUID,
    plan_id: UUID,
    approve: bool,
    actor: str,
    idempotency_key: str | None = None,
) -> PaymentPlan:
    store = Store(session, school_id)
    async with session.begin():
        route = "approve_plan" if approve else "reject_plan"
        if idempotency_key:
            saved = await store.idempotency(route, idempotency_key)
            if saved:
                previous = await store.plan(UUID(saved["plan_id"]))
                if previous is not None:
                    return previous
        plan = await store.plan(plan_id)
        if plan is None:
            raise AppError(404, "PLAN_NOT_FOUND", "Plan no encontrado")
        if plan.state != "ACCEPTED_BY_GUARDIAN":
            raise AppError(409, "PLAN_STATE_INVALID", "El plan ya fue resuelto")
        old = plan.state
        plan.state = "APPROVED" if approve else "CANCELLED"
        store.audit(
            "payment_plan", plan.id, "approved" if approve else "rejected", actor, old, plan.state
        )
        store.event(
            "payment_plan.approved" if approve else "payment_plan.rejected",
            {"school_id": str(school_id), "plan_id": str(plan.id)},
        )
        if idempotency_key:
            store.record_idempotency(route, idempotency_key, {"plan_id": str(plan.id)})
        return plan
