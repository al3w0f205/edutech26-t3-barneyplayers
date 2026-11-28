import hashlib
import hmac
from uuid import uuid4

import httpx
import pytest

from app.core.config import Settings
from app.core.time import now_utc
from app.models.tables import OutboxEvent
from app.workers import __main__ as worker


@pytest.mark.asyncio
async def test_n8n_ocr_event_signature(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        n8n_webhook_url="https://n8n.example.test/ocr",
        webhook_hmac_secret="test-secret-at-least-thirty-two-bytes",
    )
    monkeypatch.setattr(worker, "get_settings", lambda: settings)
    event = OutboxEvent(
        id=uuid4(),
        event_id=uuid4(),
        school_id=uuid4(),
        type="receipt.received",
        payload={"receipt_id": str(uuid4())},
        created_at=now_utc(),
    )

    def handle(request: httpx.Request) -> httpx.Response:
        timestamp = request.headers["X-Timestamp"]
        expected = hmac.new(
            settings.webhook_hmac_secret.encode(),
            f"{timestamp}.".encode() + request.content,
            hashlib.sha256,
        ).hexdigest()
        assert request.headers["X-Signature"] == f"sha256={expected}"
        assert request.headers["X-Event-Id"] == str(event.event_id)
        return httpx.Response(200)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        await worker.send_to_n8n(client, event)
