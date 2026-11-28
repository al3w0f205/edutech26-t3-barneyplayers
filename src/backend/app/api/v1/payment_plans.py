from uuid import UUID

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.security import Principal, current_principal, require_family, require_roles
from app.repositories.store import Store
from app.services.payment_plans import create_plan, decide_plan, options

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


@router.get("/families/{family_id}/payment-plans")
async def family_plans(
    family_id: UUID,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, str]]:
    require_family(principal, family_id)
    plans = await Store(session, principal.school_id).family_plans(family_id)
    return [{"id": str(plan.id), "state": plan.state, "total": str(plan.total)} for plan in plans]
