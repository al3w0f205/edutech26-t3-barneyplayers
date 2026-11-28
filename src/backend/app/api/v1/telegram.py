"""Chatbot por Telegram para representantes.

1. Colecturía genera el enlace del representante (POST /auth/guardian-link con REP-###).
2. El representante escribe al bot `/start <código>`: se vincula su chat (un solo uso).
3. Desde ahí pregunta por saldo, vencimiento, comprobantes o planes; responde el mismo chat
   del portal. Los avisos de cobranza también le llegan por este canal.
"""

import hmac
from typing import Any

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import telegram
from app.adapters.deepseek import DeepSeekProvider
from app.core.config import get_settings
from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal, redeem_guardian_link
from app.core.time import now_utc
from app.models.tables import ChatIdentity, Guardian
from app.repositories.store import find_chat_identity
from app.services.chat import chat_reply

router = APIRouter(prefix="/telegram", tags=["telegram"])

WELCOME = (
    "Su chat quedó vinculado a EduMatch. Puede preguntar por su saldo, la fecha de "
    "vencimiento, el estado de su comprobante o cómo ponerse al día."
)
UNLINKED = "Para usar este chat, pida a colecturía su código de acceso y envíe: /start <código>."


@router.post("/webhook")
async def webhook(
    update: dict[str, Any],
    secret: str | None = Header(default=None, alias="X-Telegram-Bot-Api-Secret-Token"),
    session: AsyncSession = Depends(get_session),
) -> dict[str, bool]:
    settings = get_settings()
    expected = settings.telegram_webhook_secret
    if not settings.telegram_bot_token or not expected:
        raise AppError(404, "TELEGRAM_DISABLED", "Telegram no está configurado")
    if not secret or not hmac.compare_digest(secret, expected):
        raise AppError(401, "TELEGRAM_SIGNATURE_INVALID", "Origen no autorizado")
    message = update.get("message")
    if not isinstance(message, dict):
        return {"ok": True}
    chat = message.get("chat")
    text = message.get("text")
    if not isinstance(chat, dict) or not isinstance(text, str) or "id" not in chat:
        return {"ok": True}
    chat_id = str(chat["id"])
    text = text.strip()[:2000]
    if text.startswith("/start"):
        code = text.removeprefix("/start").strip()
        reply = UNLINKED
        if code:
            try:
                async with session.begin():
                    principal = await redeem_guardian_link(session, code)
                    existing = await find_chat_identity(session, "telegram", chat_id)
                    if existing is None:
                        session.add(
                            ChatIdentity(
                                school_id=principal.school_id, channel="telegram",
                                chat_id=chat_id, guardian_id=principal.id, verified_at=now_utc(),
                            )
                        )  # fmt: skip
                    else:
                        existing.guardian_id = principal.id
                        existing.verified_at = now_utc()
                reply = WELCOME
            except AppError:
                reply = "El código no es válido o ya fue usado. Pida uno nuevo a colecturía."
        await telegram.send_message(chat_id, reply)
        return {"ok": True}
    identity = await find_chat_identity(session, "telegram", chat_id)
    guardian = (
        await session.get(Guardian, identity.guardian_id)
        if identity is not None and identity.guardian_id is not None
        else None
    )
    await session.rollback()
    if identity is None or guardian is None:
        await telegram.send_message(chat_id, UNLINKED)
        return {"ok": True}
    principal = Principal(guardian.id, guardian.school_id, "GUARDIAN", guardian.family_id)
    provider = DeepSeekProvider() if settings.deepseek_api_key else None
    try:
        answer = (await chat_reply(session, principal, text, None, provider))["answer"]
    except AppError as exc:
        answer = exc.detail
    await telegram.send_message(chat_id, str(answer))
    return {"ok": True}
