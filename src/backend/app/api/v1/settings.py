from typing import Any

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.security import Principal, require_roles
from app.schemas.early_payment import EarlyPaymentSettings
from app.services.early_payment import get_settings_view, update_settings

router = APIRouter(tags=["settings"])


@router.get("/settings/early-payment")
async def read_early_payment(
    principal: Principal = Depends(require_roles("COLECTURIA", "DIRECCION", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """Política vigente de descuento por pronto pago del colegio."""
    return await get_settings_view(session, principal.school_id)


@router.put("/settings/early-payment")
async def write_early_payment(
    data: EarlyPaymentSettings,
    principal: Principal = Depends(require_roles("DIRECCION", "ADMIN")),
    session: AsyncSession = Depends(get_session),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict[str, Any]:
    """Activa o ajusta el descuento por pronto pago. Queda registrado en auditoría."""
    return await update_settings(
        session, principal.school_id, data, str(principal.id), idempotency_key
    )
