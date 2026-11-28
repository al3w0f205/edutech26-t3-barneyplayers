from uuid import UUID

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal, current_principal, require_family, require_roles
from app.domain.payment_plans import plan_progress
from app.models.tables import PaymentPlan
from app.repositories.store import Store
from app.services.payment_plans import (
    PlanProposal,
    accept_plan,
    create_plan,
    decide_plan,
    options,
    recommended,
    suggest_plan,
)

router = APIRouter(tags=["payment-plans"])


class PlanInput(BaseModel):
    family_id: UUID
    installment_count: int = Field(ge=2, le=24)


class SimulateInput(BaseModel):
    family_id: UUID


@router.post("/payment-plans/simulate")
async def simulate(
    data: SimulateInput,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, object]]:
    require_family(principal, data.family_id)
    plans = await options(session, principal.school_id, data.family_id)
    return [
        {
            "total": str(plan.total),
            "installment_count": len(plan.installments),
            "installments": [
                {"due_date": part.due_date.isoformat(), "amount": str(part.amount)}
                for part in plan.installments
            ],
        }
        for plan in plans
    ]


@router.post("/payment-plans")
async def submit_plan(
    data: PlanInput,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    require_family(principal, data.family_id)
    plan = await create_plan(
        session,
        principal.school_id,
        data.family_id,
        data.installment_count,
        str(principal.id),
        idempotency_key,
    )
    return {"id": str(plan.id), "state": plan.state, "total": str(plan.total)}


@router.post("/payment-plans/{plan_id}/approve")
async def approve(
    plan_id: UUID,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    plan = await decide_plan(
        session, principal.school_id, plan_id, True, str(principal.id), idempotency_key
    )
    return {"id": str(plan.id), "state": plan.state}


@router.post("/payment-plans/{plan_id}/reject")
async def reject(
    plan_id: UUID,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    plan = await decide_plan(
        session, principal.school_id, plan_id, False, str(principal.id), idempotency_key
    )
    return {"id": str(plan.id), "state": plan.state}


@router.post("/payment-plans/{plan_id}/accept")
async def accept(
    plan_id: UUID,
    principal: Principal = Depends(require_roles("GUARDIAN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    if principal.family_id is None:
        raise AppError(403, "FAMILY_FORBIDDEN", "No puede acceder a esta familia")
    plan = await accept_plan(
        session, principal.school_id, plan_id, principal.family_id, str(principal.id)
    )
    return {"id": str(plan.id), "state": plan.state}


async def plan_view(store: Store, plan: PaymentPlan, guardian: bool) -> dict[str, object]:
    rationale = dict(plan.rationale or {})
    if guardian:
        rationale.pop("nivel_riesgo", None)  # el representante nunca ve su riesgo
    accepted_at = rationale.pop("aceptado_en", None)
    parts = await store.installments(plan.id)
    balances = {str(c.id): value for c, value in await store.open_charges(plan.family_id)}
    progress = plan_progress(
        [(str(item.charge_id), item.amount) for item in await store.plan_charges(plan.id)],
        balances,
        tuple(part.amount for part in parts),
    )
    return {
        "id": str(plan.id),
        "family_id": str(plan.family_id),
        "state": plan.state,
        "source": plan.source,
        "total": str(plan.total),
        "rationale": rationale,
        "accepted_at": accepted_at,
        "paid": str(progress.paid),
        "pending": str(progress.pending),
        "created_at": plan.created_at.isoformat(),
        "installments": [
            {
                "due_date": part.due_date.isoformat(),
                "amount": str(part.amount),
                "state": part.state,
                "pending": str(left),
            }
            for part, left in zip(parts, progress.installment_pending, strict=True)
        ],
    }


@router.get("/families/{family_id}/payment-plans")
async def family_plans(
    family_id: UUID,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, object]]:
    require_family(principal, family_id)
    store = Store(session, principal.school_id)
    plans = await store.family_plans(family_id)
    return [await plan_view(store, plan, principal.role == "GUARDIAN") for plan in plans]


@router.get("/families/{family_id}/payment-plans/recommended")
async def recommended_plan(
    family_id: UUID,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> PlanProposal:
    """Plan según la tendencia de pago (ML) con los montos del saldo vencido real."""
    require_family(principal, family_id)
    result = await recommended(session, principal.school_id, family_id)
    if principal.role == "GUARDIAN":
        result["rationale"].pop("nivel_riesgo", None)
    return result


@router.post("/families/{family_id}/payment-plans/suggest")
async def suggest(
    family_id: UUID,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Guarda el plan recomendado como SUGGESTED; luego se aprueba o rechaza en 1 clic."""
    plan = await suggest_plan(
        session, principal.school_id, family_id, str(principal.id), idempotency_key
    )
    if plan is None:
        return {"created": False, "reason": "SIN_DEUDA_O_PLAN_ABIERTO"}
    return {"created": True, **await plan_view(Store(session, principal.school_id), plan, False)}


@router.get("/payment-plans")
async def plans_by_state(
    state: str = "SUGGESTED",
    principal: Principal = Depends(require_roles("COLECTURIA", "DIRECCION", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, object]]:
    """Bandeja de planes por estado (por defecto, los sugeridos que esperan decisión)."""
    store = Store(session, principal.school_id)
    plans = await store.plans_by_state(state)
    result: list[dict[str, object]] = []
    for plan in plans:
        view = await plan_view(store, plan, False)
        family = await store.family(plan.family_id)
        view["family_code"] = family.code if family else None
        result.append(view)
    return result
