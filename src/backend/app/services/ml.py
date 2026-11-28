"""Integración con el servicio de scoring usando el historial conciliado de la BD.

El ML recomienda (score, plan, mensaje, canal); el backend guarda y una persona aprueba.
Si el servicio no está configurado o falla, quien llama usa sus reglas propias.
"""

from datetime import date
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.scoring import scoring_request
from app.core.config import get_settings
from app.core.errors import AppError
from app.domain.ml_history import ChargeRow, build_history
from app.repositories.store import Store

LEVELS = ("VERDE", "AMARILLO", "ROJO")


async def school_history(session: AsyncSession, school_id: UUID, as_of: date) -> dict[str, object]:
    store = Store(session, school_id)
    rows = [ChargeRow(*row) for row in await store.ml_history_rows(as_of)]
    return build_history(rows, await store.broken_promise_months(as_of))


def enabled() -> bool:
    return bool(get_settings().scoring_url)


async def school_scores(
    session: AsyncSession, school_id: UUID, as_of: date
) -> dict[str, dict[str, object]]:
    """Score ML de todas las familias del colegio (una sola llamada). {} si no hay ML."""
    if not enabled():
        return {}
    history = await school_history(session, school_id, as_of)
    if not history["pensiones"]:
        return {}
    try:
        result = await scoring_request("POST", "/recalcular", history, timeout=60)
    except AppError:
        return {}
    scores = result.get("scores") if isinstance(result, dict) else None
    if not isinstance(scores, list):
        return {}
    return {
        str(item["representante_codigo"]): item
        for item in scores
        if isinstance(item, dict) and "representante_codigo" in item
    }


def valid_prediction(item: dict[str, object] | None) -> tuple[int, str, str, list[object]] | None:
    """Valida la respuesta del ML antes de guardarla: (score, nivel, versión, factores)."""
    if not item:
        return None
    score, level, version = item.get("score"), item.get("nivel"), item.get("modelo_version")
    factors = item.get("factores")
    if (
        type(score) is int
        and 0 <= score <= 100
        and level in LEVELS
        and isinstance(version, str)
        and 0 < len(version) <= 45
    ):
        return score, str(level), version, list(factors) if isinstance(factors, list) else []
    return None


async def family_action(
    session: AsyncSession, school_id: UUID, family_code: str, as_of: date
) -> dict[str, object] | None:
    """Mejor acción, plan recomendado, fecha y borrador de mensaje para una familia."""
    if not enabled():
        return None
    history = await school_history(session, school_id, as_of)
    if not history["pensiones"]:
        return None
    settings = get_settings()
    try:
        result = await scoring_request(
            "POST",
            "/accion",
            {
                "representante_codigo": family_code,
                "historial": history,
                "nombre_contacto": settings.contact_name,
                "colegio": settings.school_display_name,
            },
            timeout=30,
        )
    except AppError:
        return None
    return result if isinstance(result, dict) else None


async def chatbot_tool(
    session: AsyncSession,
    school_id: UUID,
    name: str,
    profile: str,
    arguments: dict[str, object],
    as_of: date,
) -> dict[str, object] | None:
    """Herramienta de solo lectura del ML con el historial de la BD. None si no hay ML."""
    if not enabled():
        return None
    history = await school_history(session, school_id, as_of)
    if not history["pensiones"]:
        return None
    try:
        result = await scoring_request(
            "POST",
            "/chatbot/ejecutar",
            {"nombre": name, "perfil": profile, "argumentos": arguments, "historial": history},
            timeout=30,
        )
    except AppError:
        return None
    return result if isinstance(result, dict) else None
