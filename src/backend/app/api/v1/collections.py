from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal, current_principal, require_family, require_roles
from app.core.time import today_guayaquil
from app.repositories.store import Store
from app.services import ml
from app.services.collections import run_collections
from app.services.early_payment import quote_view, quotes_for_charges
from app.services.service_blocks import block_service

router = APIRouter(tags=["collections"])
STAFF = ("COLECTURIA", "DIRECCION", "ADMIN")


class RunInput(BaseModel):
    as_of: date | None = None
    window_days: int | None = Field(default=None, ge=0, le=60)
    dry_run: bool = False


class BlockInput(BaseModel):
    service: str = Field(min_length=3, max_length=30)
    student_id: UUID | None = None
    reason: str = Field(default="", max_length=500)


@router.post("/collections/run")
async def run(
    data: RunInput,
    principal: Principal = Depends(require_roles("ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Corre la cobranza preventiva del día (la misma que el cron diario)."""
    as_of = data.as_of or today_guayaquil()
    if as_of > today_guayaquil():
        raise AppError(400, "FUTURE_DATE_INVALID", "La fecha de corte no puede ser futura")
    return await run_collections(
        session, principal.school_id, as_of, data.window_days, data.dry_run
    )


@router.get("/collections/contacts")
async def contacts(
    family_id: UUID | None = None,
    limit: int = 100,
    principal: Principal = Depends(require_roles(*STAFF)),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, object]]:
    store = Store(session, principal.school_id)
    codes = dict(await store.families_with_codes())
    return [
        {
            "id": str(item.id),
            "family_id": str(item.family_id),
            "family_code": codes.get(item.family_id),
            "kind": item.kind,
            "channel": item.channel,
            "period": item.period,
            "message": item.message,
            "created_at": item.created_at.isoformat(),
        }
        for item in await store.contacts(family_id, min(max(limit, 1), 500))
    ]


@router.get("/families/{family_id}/recommended-action")
async def recommended_action(
    family_id: UUID,
    principal: Principal = Depends(require_roles(*STAFF)),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Lo que sugiere el ML para colecturía: nivel, factores, fecha, mensaje, plan y guion."""
    store = Store(session, principal.school_id)
    family = await store.family(family_id)
    if family is None:
        raise AppError(404, "FAMILY_NOT_FOUND", "Familia no encontrada")
    action = await ml.family_action(session, principal.school_id, family.code, today_guayaquil())
    if action is None:
        raise AppError(503, "SCORING_UNAVAILABLE", "Scoring no disponible")
    return action


@router.post("/families/{family_id}/service-blocks")
async def create_block(
    family_id: UUID,
    data: BlockInput,
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    block = await block_service(
        session, principal.school_id, family_id, data.service, data.student_id, data.reason,
        str(principal.id),
    )  # fmt: skip
    return {"id": str(block.id), "service": block.service, "state": block.state}


@router.get("/families/{family_id}/service-blocks")
async def list_blocks(
    family_id: UUID,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, object]]:
    require_family(principal, family_id)
    return [
        {
            "id": str(block.id),
            "service": block.service,
            "student_id": str(block.student_id) if block.student_id else None,
            "state": block.state,
            "reason": block.reason if principal.role != "GUARDIAN" else "",
            "created_at": block.created_at.isoformat(),
            "unblocked_at": block.unblocked_at.isoformat() if block.unblocked_at else None,
        }
        for block in await Store(session, principal.school_id).family_blocks(family_id)
    ]


@router.get("/families/{family_id}/overview")
async def overview(
    family_id: UUID,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Ficha de la familia en una llamada: saldo, cargos, riesgo, planes, bloqueos y contactos.

    El representante ve su información, pero nunca su score ni semáforo.
    """
    require_family(principal, family_id)
    store = Store(session, principal.school_id)
    family = await store.family(family_id)
    if family is None:
        raise AppError(404, "FAMILY_NOT_FOUND", "Familia no encontrada")
    balance, overdue = await store.family_balance(family_id)
    today = today_guayaquil()
    charges = await store.open_charges(family_id)
    quotes = await quotes_for_charges(store, family_id, today, charges)
    risk = await store.latest_risk(family_id)
    guardian = principal.role == "GUARDIAN"
    return {
        "family_id": str(family.id),
        "family_code": family.code,
        "as_of": today.isoformat(),
        "students": [
            {"id": str(sid), "code": code} for sid, code in await store.family_students(family_id)
        ],
        "balance_usd": str(balance),
        "overdue_usd": str(overdue),
        "open_charges": [
            {
                "id": str(charge.id),
                "period": charge.period,
                "concept": charge.concept,
                "due_date": charge.due_date.isoformat(),
                "balance_usd": str(remaining),
                "overdue": charge.due_date < today,
                "early_payment": quote_view(quotes[charge.id]),
            }
            for charge, remaining in charges
        ],
        "risk": None
        if guardian or risk is None
        else {
            "score": risk.score,
            "traffic_light": risk.traffic_light,
            "model_version": risk.model_version,
            "reasons": risk.reasons,
            "calculated_at": risk.calculated_at.isoformat(),
        },
        "plans": [
            {
                "id": str(plan.id),
                "state": plan.state,
                "source": plan.source,
                "total": str(plan.total),
            }
            for plan in await store.family_plans(family_id)
        ],
        "service_blocks": [
            {"service": block.service, "state": block.state}
            for block in await store.family_blocks(family_id)
        ],
        "contacts": []
        if guardian
        else [
            {"kind": item.kind, "period": item.period, "created_at": item.created_at.isoformat()}
            for item in await store.contacts(family_id, 20)
        ],
    }
