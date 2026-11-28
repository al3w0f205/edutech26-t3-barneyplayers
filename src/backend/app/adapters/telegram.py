"""Canal Telegram (Bot API). Solo envía texto; el token se carga por variable de entorno."""

import httpx

from app.core.config import get_settings

API = "https://api.telegram.org"


async def send_message(chat_id: str, text: str) -> None:
    token = get_settings().telegram_bot_token
    if not token:
        return
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.post(
            f"{API}/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True},
        )
        response.raise_for_status()
