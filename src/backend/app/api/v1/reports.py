import csv
import io
from collections.abc import Iterator
from datetime import date
from typing import Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response, StreamingResponse
from openpyxl import Workbook
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.scoring import scoring_request
from app.core.config import get_settings
from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal, require_roles
from app.domain.reports import escape_formula
from app.repositories.reports import ReportsRepository
from app.repositories.store import Store
from app.services.reports import as_of_for, projection, summary

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/rector-panel")
async def rector_panel(
    principal: Principal = Depends(require_roles("DIRECCION", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    counts = await Store(session, principal.school_id).reconciliation_counts()
    panel = None
    if str(principal.school_id) == get_settings().scoring_demo_school_id:
        panel = await scoring_request("GET", "/panel-rector")
    return {"reconciliation": counts, "scoring": panel}


@router.get("/policy-simulation")
async def policy_simulation(
    cobertura: str = Query(
        default="AMARILLO,ROJO",
        pattern=r"^(VERDE|AMARILLO|ROJO)(,(VERDE|AMARILLO|ROJO)){0,2}$",
    ),
    canal: Literal["whatsapp", "sms", "llamada"] = "whatsapp",
    descuento: float = Query(default=0.0, ge=0, le=0.2),
    efectividad: float = Query(default=0.09, ge=0.03, le=0.15),
    principal: Principal = Depends(require_roles("DIRECCION", "ADMIN")),
) -> object:
    """Simulador de políticas de cobranza. Es una estimación: no cambia nada en el sistema."""
    if str(principal.school_id) != get_settings().scoring_demo_school_id:
        raise AppError(404, "SIMULATION_UNAVAILABLE", "No hay simulador para este colegio")
    query = urlencode(
        {
            "cobertura": cobertura,
            "canal": canal,
            "descuento": descuento,
            "efectividad": efectividad,
            "simulaciones": 60,
        }
    )
    # La simulación Monte Carlo tarda bastante más que una consulta normal.
    return await scoring_request("GET", f"/simular-politica?{query}", timeout=45)


@router.get("/plan-simulation")
async def plan_simulation(
    pct: float = Query(default=0.2, ge=0.05, le=0.5),
    aceptacion: float = Query(default=0.5, ge=0.1, le=0.9),
    principal: Principal = Depends(require_roles("DIRECCION", "ADMIN")),
) -> object:
    """Planes de pago al `pct` de familias con más riesgo. Es una estimación: no crea planes."""
    if str(principal.school_id) != get_settings().scoring_demo_school_id:
        raise AppError(404, "SIMULATION_UNAVAILABLE", "No hay simulador para este colegio")
    query = urlencode({"pct": pct, "aceptacion": aceptacion})
    return await scoring_request("GET", f"/simular-planes?{query}", timeout=20)


MONTH = r"^\d{4}-(0[1-9]|1[0-2])$"


@router.get("/summary")
async def report_summary(
    month: str | None = Query(default=None, pattern=MONTH),
    as_of: date | None = None,
    principal: Principal = Depends(require_roles("COLECTURIA", "DIRECCION", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    return await summary(session, principal.school_id, as_of_for(month, as_of))


@router.get("/collection-projection")
async def collection_projection(
    month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    principal: Principal = Depends(require_roles("COLECTURIA", "DIRECCION", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    return await projection(session, principal.school_id, month)


@router.get("/delinquency-aging")
async def delinquency_aging(
    month: str | None = Query(default=None, pattern=MONTH),
    as_of: date | None = None,
    principal: Principal = Depends(require_roles("COLECTURIA", "DIRECCION", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    cutoff = as_of_for(month, as_of)
    rows = await ReportsRepository(session, principal.school_id).aging(cutoff)
    by_bucket = dict(rows)
    return {
        "0_30": str(by_bucket.get(1, 0)),
        "31_60": str(by_bucket.get(2, 0)),
        "61_90": str(by_bucket.get(3, 0)),
        "over_90": str(by_bucket.get(4, 0)),
        "as_of": cutoff.isoformat(),
    }


@router.get("/export")
async def export(
    type: str,
    principal: Principal = Depends(require_roles("COLECTURIA", "DIRECCION", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> Response:
    if type not in ("csv", "xlsx"):
        raise AppError(400, "EXPORT_TYPE_INVALID", "Tipo de exportación inválido")
    rows = await ReportsRepository(session, principal.school_id).export_rows(as_of_for(None, None))
    header = ("familia", "estudiante", "concepto", "periodo", "saldo_usd")
    safe_rows = [tuple(escape_formula(item) for item in row[:4]) + (str(row[4]),) for row in rows]
    if type == "csv":

        def generate() -> Iterator[bytes]:
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(header)
            yield buffer.getvalue().encode("utf-8-sig")
            for row in safe_rows:
                buffer.seek(0)
                buffer.truncate(0)
                writer.writerow(row)
                yield buffer.getvalue().encode("utf-8")

        return StreamingResponse(
            generate(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=cartera.csv"},
        )
    book = Workbook(write_only=True)
    sheet = book.create_sheet("Cartera")
    sheet.append(header)
    for row in safe_rows:
        sheet.append(row)
    output = io.BytesIO()
    book.save(output)
    return Response(
        output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=cartera.xlsx"},
    )
