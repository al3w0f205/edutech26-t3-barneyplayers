import asyncio
import hashlib
import hmac
import json
import random
from datetime import timedelta

import httpx
from sqlalchemy import or_, select

from app.core.config import get_settings
from app.core.database import session_factory
from app.core.time import now_utc
from app.models.tables import OutboxEvent


async def deliver_one(client: httpx.AsyncClient) -> bool:
    settings = get_settings()
    if not settings.n8n_webhook_url:
        return False
    async with session_factory() as session, session.begin():
        event = await session.scalar(
            select(OutboxEvent)
            .where(
                OutboxEvent.state == "PENDING",
                or_(
                    OutboxEvent.next_attempt_at.is_(None), OutboxEvent.next_attempt_at <= now_utc()
                ),
            )
            .order_by(OutboxEvent.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if event is None:
            return False
        body = json.dumps(
            {
                "event_id": str(event.event_id),
                "schema_version": 1,
                "school_id": str(event.school_id),
                "type": event.type,
                "occurred_at": event.created_at.isoformat(),
                "payload": event.payload,
            },
            separators=(",", ":"),
        ).encode()
        timestamp = str(int(now_utc().timestamp()))
        signature = hmac.new(
            settings.webhook_hmac_secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256
        ).hexdigest()
        try:
            response = await client.post(
                settings.n8n_webhook_url,
                content=body,
                headers={
                    "Content-Type": "application/json",
                    "X-Event-Id": str(event.event_id),
                    "X-Event-Type": event.type,
                    "X-Timestamp": timestamp,
                    "X-Signature": f"sha256={signature}",
                },
                timeout=10,
            )
            response.raise_for_status()
            event.state = "DELIVERED"
        except (httpx.HTTPError, ValueError):
            event.attempts += 1
            if event.attempts >= 8:
                event.state = "DEAD"
            else:
                delay = min(3600, 2**event.attempts) + random.uniform(0, 1)
                event.next_attempt_at = now_utc() + timedelta(seconds=delay)
        return True


async def run() -> None:
    async with httpx.AsyncClient() as client:
        while True:
            if not await deliver_one(client):
                await asyncio.sleep(2)


if __name__ == "__main__":
    asyncio.run(run())
