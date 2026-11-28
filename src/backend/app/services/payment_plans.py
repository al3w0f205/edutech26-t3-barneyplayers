from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import TypedDict
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.time import now_utc, today_guayaquil
from app.domain.payment_plans import (
    PlanOption,
    PlanRules,
    ProposedInstallment,
    cover_charges,
    ml_plan_shape,
    simulate_plans,
    split_amount,
)
from app.models.tables import ContactLog, Installment, PaymentPlan, PaymentPlanCharge
from app.repositories.store import Store
from app.services import ml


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
        await link_charges(store, school_id, plan, family_id)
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
        if plan.state not in ("ACCEPTED_BY_GUARDIAN", "SUGGESTED"):
            raise AppError(409, "PLAN_STATE_INVALID", "El plan ya fue resuelto")
        old = plan.state
        plan.state = "APPROVED" if approve else "CANCELLED"
        store.audit(
            "payment_plan", plan.id, "approved" if approve else "rejected", actor, old, plan.state
        )
        if approve and old == "SUGGESTED":
            parts = await store.installments(plan.id)
            detail = "; ".join(f"{p.due_date.strftime('%d/%m')}: USD {p.amount}" for p in parts)
            message = (
                "Colecturía preparó un acuerdo de pago según su forma de pagar: "
                f"{len(parts)} cuota(s) — {detail}. Total USD {plan.total}. "
                "Puede aceptarlo o pedir otra opción en el portal."
            )
            store.event(
                "payment_plan.offered",
                {"school_id": str(school_id), "plan_id": str(plan.id), "message": message},
            )
            period = today_guayaquil().strftime("%Y-%m")
            if not await store.contact_exists(plan.family_id, "PLAN_OFFER", period):
                store.add(
                    ContactLog(
                        school_id=school_id, family_id=plan.family_id, kind="PLAN_OFFER",
                        channel="email", period=period, message=message,
                    )
                )  # fmt: skip
        else:
            store.event(
                "payment_plan.approved" if approve else "payment_plan.rejected",
                {"school_id": str(school_id), "plan_id": str(plan.id)},
            )
        if idempotency_key:
            store.record_idempotency(route, idempotency_key, {"plan_id": str(plan.id)})
        return plan


async def link_charges(store: Store, school_id: UUID, plan: PaymentPlan, family_id: UUID) -> None:
    """Registra qué cargos vencidos cubre el plan (del más antiguo al más reciente)."""
    today = today_guayaquil()
    overdue = [
        (str(charge.id), balance)
        for charge, balance in await store.open_charges(family_id)
        if charge.due_date < today
    ]
    for charge_id, amount in cover_charges(plan.total, overdue):
        store.add(
            PaymentPlanCharge(
                school_id=school_id, plan_id=plan.id, charge_id=UUID(charge_id), amount=amount
            )
        )


class InstallmentView(TypedDict):
    due_date: str
    amount_usd: str


class PlanProposal(TypedDict):
    family_id: str
    family_code: str
    overdue_usd: str
    source: str
    installments: list[InstallmentView]
    rationale: dict[str, str]


async def recommended(session: AsyncSession, school_id: UUID, family_id: UUID) -> PlanProposal:
    """Plan según la tendencia de pago de la familia (ML) con montos del saldo real.

    Si el ML no está disponible, se devuelve la opción determinista más corta.
    """
    store = Store(session, school_id)
    family = await store.family(family_id)
    if family is None:
        raise AppError(404, "FAMILY_NOT_FOUND", "Familia no encontrada")
    _, overdue = await store.family_balance(family_id)
    settings = await store.settings()
    rules = PlanRules(settings.max_installments, settings.min_down_payment_pct, settings.due_day)
    today = today_guayaquil()
    if overdue <= 0:
        return {"family_id": str(family_id), "family_code": family.code, "overdue_usd": "0.00",
                "source": "NONE", "installments": [], "rationale": {}}  # fmt: skip
    action = await ml.family_action(session, school_id, family.code, today)
    shape = ml_plan_shape(action, today, rules) if action else None
    if shape is not None:
        installments = split_amount(overdue, shape.due_dates)
        # El texto lo arma el backend con sus montos; el del ML queda como patrón de pago
        amounts = sorted({part.amount for part in installments})
        shape = replace(
            shape,
            description=(
                f"La deuda vencida de USD {overdue} en {len(installments)} cuota(s) de "
                f"USD {amounts[-1]}, junto a la pensión del mes, según su forma de pagar."
            ),
        )
        rationale: dict[str, str] = {
            "tipo": shape.plan_type,
            "patron": shape.pattern,
            "descripcion": shape.description,
            "justificacion": shape.rationale,
            "nivel_riesgo": str(action.get("nivel", "")) if action else "",
        }
        source = "ML"
    else:
        fallback = simulate_plans(overdue, today, rules)
        installments = fallback[0].installments if fallback else ()
        rationale = {"descripcion": "Opción determinista más corta según las reglas del colegio."}
        source = "MANUAL"
    return {
        "family_id": str(family_id),
        "family_code": family.code,
        "overdue_usd": str(overdue),
        "source": source,
        "installments": [
            {"due_date": part.due_date.isoformat(), "amount_usd": str(part.amount)}
            for part in installments
        ],
        "rationale": rationale,
    }


async def suggest_plan(
    session: AsyncSession,
    school_id: UUID,
    family_id: UUID,
    actor: str,
    idempotency_key: str | None = None,
) -> PaymentPlan | None:
    """Crea la propuesta del ML en estado SUGGESTED. Colecturía la aprueba o rechaza.

    Devuelve None si la familia no tiene deuda vencida o ya tiene un plan abierto.
    """
    proposal = await recommended(session, school_id, family_id)
    await session.rollback()
    parts = [
        ProposedInstallment(date.fromisoformat(item["due_date"]), Decimal(item["amount_usd"]))
        for item in proposal["installments"]
    ]
    if not parts:
        return None
    store = Store(session, school_id)
    async with session.begin():
        if idempotency_key:
            saved = await store.idempotency("suggest_plan", idempotency_key)
            if saved:
                return await store.plan(UUID(saved["plan_id"]))
        await store.lock("plan", str(family_id))
        if await store.open_plan(family_id) is not None:
            return None
        total = sum((part.amount for part in parts), Decimal("0.00"))
        plan = PaymentPlan(
            school_id=school_id,
            family_id=family_id,
            state="SUGGESTED",
            total=total,
            source=proposal["source"],
            rationale=dict(proposal["rationale"]),
        )
        store.add(plan)
        await store.flush()
        await link_charges(store, school_id, plan, family_id)
        for part in parts:
            store.add(
                Installment(
                    school_id=school_id,
                    plan_id=plan.id,
                    due_date=part.due_date,
                    amount=part.amount,
                    state="PENDING",
                )
            )
        store.audit(
            "payment_plan", plan.id, "suggested", actor, None, plan.state,
            {"source": plan.source, "total_usd": str(total)},
        )  # fmt: skip
        if idempotency_key:
            store.record_idempotency("suggest_plan", idempotency_key, {"plan_id": str(plan.id)})
        return plan


async def accept_plan(
    session: AsyncSession,
    school_id: UUID,
    plan_id: UUID,
    family_id: UUID,
    actor: str,
) -> PaymentPlan:
    """La familia acepta el plan ofrecido. Repetirlo no cambia nada."""
    store = Store(session, school_id)
    async with session.begin():
        plan = await store.plan(plan_id)
        if plan is None or plan.family_id != family_id:
            raise AppError(404, "PLAN_NOT_FOUND", "Plan no encontrado")
        if plan.state != "APPROVED":
            raise AppError(409, "PLAN_STATE_INVALID", "El plan no está disponible para aceptar")
        rationale = dict(plan.rationale or {})
        if "aceptado_en" in rationale:
            return plan
        rationale["aceptado_en"] = now_utc().isoformat()
        plan.rationale = rationale
        store.audit("payment_plan", plan.id, "accepted_by_guardian", actor, plan.state, plan.state)
        store.event("payment_plan.accepted", {"school_id": str(school_id), "plan_id": str(plan.id)})
        return plan
