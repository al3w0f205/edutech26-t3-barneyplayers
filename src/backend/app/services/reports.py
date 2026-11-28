from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import today_guayaquil
from app.domain.reports import project_collection
from app.repositories.reports import ReportsRepository
from app.repositories.store import Store


def month_bounds(month: str) -> tuple[date, date]:
    start = date.fromisoformat(f"{month}-01")
    if start.month == 12:
        end = date(start.year + 1, 1, 1)
    else:
        end = date(start.year, start.month + 1, 1)
    return start, end


async def summary(session: AsyncSession, school_id: UUID) -> dict[str, object]:
    today = today_guayaquil()
    start, end = month_bounds(f"{today.year:04d}-{today.month:02d}")
    raw = await ReportsRepository(session, school_id).summary(start, end)
    states = raw["receipt_states"]
    receipt_count = sum(states.values())
    families = raw["families"]
    settings = await Store(session, school_id).settings()
    return {
        "month": start.strftime("%Y-%m"),
        "revenue_usd": str(raw["revenue"]),
        "overdue_usd": str(raw["overdue"]),
        "families_current_pct": str(
            (Decimal(raw["families_current"]) * 100 / Decimal(families)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if families
            else Decimal("0.00")
        ),
        "receipt_states": states,
        "auto_matched_pct": str(
            (Decimal(raw["matched_auto"]) * 100 / Decimal(receipt_count)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if receipt_count
            else Decimal("0.00")
        ),
        "estimated_hours_saved": str(
            (
                Decimal(raw["matched_auto"]) * settings.manual_minutes_per_receipt / Decimal(60)
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        ),
    }


async def projection(session: AsyncSession, school_id: UUID, month: str) -> dict[str, str]:
    start, end = month_bounds(month)
    rows = await ReportsRepository(session, school_id).projection_rows(start, end)
    values = project_collection([(balance, score) for _, balance, score in rows])
    return {"month": month, **{key: str(value) for key, value in values.items()}}
