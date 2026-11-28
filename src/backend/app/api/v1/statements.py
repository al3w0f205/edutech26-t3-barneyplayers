import csv
import datetime as dt
import io
import os
from decimal import Decimal
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Header, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal, require_roles
from app.core.time import real_today, today_guayaquil
from app.repositories.store import Store
from app.services.promises import update_family_promises
from app.services.reconciliation import reconcile_receipt
from app.services.statements import import_statement

router = APIRouter(prefix="/statements", tags=["statements"])


@router.get("")
async def list_statements(
    principal: Principal = Depends(require_roles("COLECTURIA", "DIRECCION", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, str | None]]:
    statements = await Store(session, principal.school_id).statements()
    return [
        {
            "id": str(statement.id),
            "bank": statement.bank,
            "date_from": statement.date_from.isoformat() if statement.date_from else None,
            "date_to": statement.date_to.isoformat() if statement.date_to else None,
            "created_at": statement.created_at.isoformat(),
            "parser_name": statement.parser_name,
            "parser_version": statement.parser_version,
        }
        for statement in statements
    ]


@router.post("")
async def post_statement(
    file: UploadFile = File(),
    idempotency_key: str = Header(alias="Idempotency-Key"),
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    data = await file.read(10_485_761)
    return await import_and_reconcile(session, principal, data, idempotency_key)


class MovementInput(BaseModel):
    """Un movimiento copiado de la banca en línea del colegio (la fuente de verdad)."""

    bank: str = Field(min_length=2, max_length=60)
    reference: str = Field(min_length=1, max_length=60, pattern=r"^[0-9A-Za-z .\-/]+$")
    date: dt.date
    amount: Decimal = Field(gt=0, le=100_000, decimal_places=2)
    description: str = Field(default="TRANSFERENCIA", max_length=80)
    student_code: str | None = Field(default=None, max_length=20, pattern=r"^[A-Z0-9\-]+$")


@router.post("/movement")
async def post_movement(
    data: MovementInput,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Registra un movimiento del banco como un extracto de una fila y cruza los pendientes."""
    # Fecha real, no la de negocio: en la demo (BUSINESS_DATE en enero) una transferencia
    # real de hoy no es "futura".
    # Una transferencia de fin de semana o feriado lleva la fecha en que se acredita: hasta 3 días.
    if data.date > max(today_guayaquil(), real_today()) + dt.timedelta(days=3):
        raise AppError(400, "FUTURE_DATE_INVALID", "La fecha del movimiento no puede ser futura")
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["banco", "referencia", "fecha", "monto", "descripcion", "codigo_sugerido"])
    writer.writerow(
        [
            data.bank.strip(),
            data.reference.strip(),
            data.date.isoformat(),
            f"{data.amount:.2f}",
            data.description.strip() or "TRANSFERENCIA",
            data.student_code or "",
        ]
    )
    return await import_and_reconcile(session, principal, out.getvalue().encode(), idempotency_key)


DEMO_STATEMENTS = {"dia1": "extracto_bancario_dia1.csv", "dia2": "extracto_bancario_dia2.csv"}


@router.post("/demo/{day}")
async def post_demo_statement(
    day: Literal["dia1", "dia2"],
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Carga el extracto sintético del día 1 o 2 (solo el colegio de la demo); no duplica."""
    if str(principal.school_id) != get_settings().scoring_demo_school_id:
        raise AppError(
            404, "DEMO_UNAVAILABLE", "No hay extractos de demostración para este colegio"
        )
    path = Path(os.environ.get("DEMO_DATA_DIR", "/data")) / DEMO_STATEMENTS[day]
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise AppError(
            404, "DEMO_UNAVAILABLE", "No se encontró el extracto de demostración"
        ) from exc
    return await import_and_reconcile(session, principal, data, None)


async def import_and_reconcile(
    session: AsyncSession, principal: Principal, data: bytes, idempotency_key: str | None
) -> dict[str, object]:
    """Importa el extracto y vuelve a cruzar los comprobantes que esperaban al banco."""
    result = await import_statement(
        session, principal.school_id, data, str(principal.id), idempotency_key
    )
    matched = await reconcile_pending(session, principal.school_id)
    return {**result, "matched_now": matched}


async def reconcile_pending(session: AsyncSession, school_id: UUID) -> int:
    pending = await Store(session, school_id).pending_receipts()
    pending_ids = [(receipt.id, receipt.family_id) for receipt in pending]
    await session.rollback()
    matched = 0
    for receipt_id, family_id in pending_ids:
        state = await reconcile_receipt(session, school_id, receipt_id)
        if state == "MATCHED":
            matched += 1
            await update_family_promises(session, school_id, family_id, today_guayaquil())
    return matched
