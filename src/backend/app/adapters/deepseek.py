import asyncio

import httpx

from app.core.config import get_settings
from app.core.errors import AppError
from app.ports.llm import LlmReply


class DeepSeekProvider:
    async def complete(self, system: str, user: str) -> LlmReply:
        settings = get_settings()
        if not settings.deepseek_api_key:
            raise AppError(503, "CHAT_UNAVAILABLE", "Chatbot no configurado")
        body = {
            "model": settings.deepseek_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "thinking": {"type": "disabled"},
            "max_tokens": 320,
            "temperature": 0.2,
            "stream": False,
        }
        async with httpx.AsyncClient(timeout=20) as client:
            for attempt in range(3):
                try:
                    response = await client.post(
                        f"{settings.deepseek_base_url.rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {settings.deepseek_api_key}"},
                        json=body,
                    )
                    if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                        await asyncio.sleep(2**attempt)
                        continue
                    response.raise_for_status()
                    payload = response.json()
                    choice = payload["choices"][0]
                    text = choice["message"]["content"]
                    usage = payload.get("usage", {})
                    if not isinstance(text, str) or not text.strip():
                        raise ValueError("Respuesta vacía")
                    return LlmReply(
                        text=text.strip(),
                        input_tokens=int(usage.get("prompt_tokens", 0)),
                        output_tokens=int(usage.get("completion_tokens", 0)),
                        truncated=choice.get("finish_reason") == "length",
                    )
                except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
                    if attempt == 2:
                        raise AppError(
                            502, "CHAT_PROVIDER_FAILED", "Chatbot temporalmente no disponible"
                        ) from exc
        raise AppError(502, "CHAT_PROVIDER_FAILED", "Chatbot temporalmente no disponible")
