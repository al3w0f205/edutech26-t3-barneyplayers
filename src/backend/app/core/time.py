from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo


def now_utc() -> datetime:
    return datetime.now(UTC)


def today_guayaquil() -> date:
    return now_utc().astimezone(ZoneInfo("America/Guayaquil")).date()
