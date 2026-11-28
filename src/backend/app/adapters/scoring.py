import httpx

from app.core.config import get_settings
from app.core.errors import AppError


async def scoring_request(
    method: str, path: str, payload: dict[str, object] | None = None, timeout: float = 5
) -> object:
    base = get_settings().scoring_url
    if not base:
        raise AppError(503, "SCORING_UNAVAILABLE", "Scoring no configurado")
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.request(method, base.rstrip("/") + path, json=payload)
            response.raise_for_status()
            result: object = response.json()
            return result
    except (httpx.HTTPError, ValueError) as exc:
        raise AppError(503, "SCORING_UNAVAILABLE", "Scoring no disponible") from exc
