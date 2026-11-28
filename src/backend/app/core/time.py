from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo


def now_utc() -> datetime:
    return datetime.now(UTC)


def real_today() -> date:
    """Fecha real en Guayaquil, ignorando BUSINESS_DATE."""
    return now_utc().astimezone(ZoneInfo("America/Guayaquil")).date()


def today_guayaquil() -> date:
    """Fecha de negocio. Con BUSINESS_DATE (demo) todo el sistema calcula vencimientos a ese día."""
    from app.core.config import get_settings

    fixed = get_settings().business_date
    if fixed is not None:
        return fixed
    return now_utc().astimezone(ZoneInfo("America/Guayaquil")).date()
