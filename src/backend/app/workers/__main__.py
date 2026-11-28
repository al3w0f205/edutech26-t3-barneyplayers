import asyncio
import hashlib
import hmac
import json
import random
import smtplib
from datetime import timedelta

import httpx
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import telegram
from app.adapters.smtp import SmtpEmailNotifier
from app.core.config import get_settings
from app.core.database import session_factory
from app.core.time import now_utc, today_guayaquil
from app.models.tables import OutboxEvent
from app.ports.notifier import EmailNotifier
from app.repositories.store import Store
from app.services.payment_confirmation import confirmation

SUBJECTS = {
    "payment.reconciled": "EduMatch: pago confirmado",
    "receipt.needs_review": "EduMatch: comprobante en revisión",
    "receipt.rejected": "EduMatch: comprobante rechazado",
    "receipt.resubmit_requested": "EduMatch: reenviar comprobante",
    "payment_plan.proposed": "EduMatch: plan de pago recibido",
    "payment_plan.approved": "EduMatch: plan de pago aprobado",
    "payment_plan.rejected": "EduMatch: plan de pago no aprobado",
    "risk.alert": "EduMatch: contacto de colecturía",
    "promise.broken": "EduMatch: promesa de pago vencida",
    "reminder.preventive": "EduMatch: recordatorio de su pensión",
    "payment_plan.offered": "EduMatch: acuerdo de pago para su familia",
    "service.unblocked": "EduMatch: servicio reactivado",
}


async def send_to_n8n(client: httpx.AsyncClient, event: OutboxEvent) -> None:
    settings = get_settings()
    if not settings.n8n_webhook_url:
        raise RuntimeError("N8N_WEBHOOK_URL no configurada")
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


async def recompute_family(event: OutboxEvent) -> None:
    """Recalcula el riesgo de la familia tras un pago (sesión propia, su propia transacción)."""
    from uuid import UUID

    from app.core.errors import AppError
    from app.services.risk import assess_family

    async with session_factory() as other:
        try:
            await assess_family(
                other, event.school_id, UUID(event.payload["family_id"]), today_guayaquil()
            )
        except AppError as exc:
            raise RuntimeError(exc.code) from exc


async def send_telegram(session: AsyncSession, event: OutboxEvent, body: str) -> None:
    """Copia por Telegram a los representantes que vincularon su chat (si hay bot)."""
    if not get_settings().telegram_bot_token:
        return
    store = Store(session, event.school_id)
    for chat_id in await store.telegram_chats(event.payload):
        try:
            await telegram.send_message(chat_id, f"{SUBJECTS[event.type]}\n\n{body}")
        except httpx.HTTPError:
            continue  # el correo ya salió; Telegram es un canal adicional


async def deliver_one(client: httpx.AsyncClient, notifier: EmailNotifier) -> bool:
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
        try:
            if event.type == "receipt.received":
                await send_to_n8n(client, event)
            elif event.type == "risk.recompute":
                await recompute_family(event)
            elif event.type in SUBJECTS:
                emails = await Store(session, event.school_id).notification_emails(event.payload)
                if not emails:
                    raise RuntimeError("Sin destinatario de notificación")
                body = (
                    "El estado de su solicitud cambió. "
                    "Ingrese al portal de EduMatch para consultar el detalle."
                )
                if event.type == "payment.reconciled" and "receipt_id" in event.payload:
                    from uuid import UUID

                    details = await confirmation(
                        session, event.school_id, UUID(event.payload["receipt_id"])
                    )
                    if details:
                        body = (
                            f"Su pago por USD {details['paid_usd']} fue conciliado. "
                            "Ingrese al portal de EduMatch para consultar los cargos cubiertos "
                            "y su saldo actual."
                        )
                message = event.payload.get("message")
                if isinstance(message, str) and message:
                    body = message
                for email in dict.fromkeys(emails):
                    await notifier.send(
                        email,
                        SUBJECTS[event.type],
                        body,
                    )
                await send_telegram(session, event, body)
            event.state = "DELIVERED"
        except (httpx.HTTPError, OSError, RuntimeError, smtplib.SMTPException):
            event.attempts += 1
            if event.attempts >= 8:
                event.state = "DEAD"
            else:
                delay = min(3600, 2**event.attempts) + random.uniform(0, 1)
                event.next_attempt_at = now_utc() + timedelta(seconds=delay)
        return True


async def run() -> None:
    async with httpx.AsyncClient() as client:
        notifier = SmtpEmailNotifier()
        while True:
            if not await deliver_one(client, notifier):
                await asyncio.sleep(2)


if __name__ == "__main__":
    asyncio.run(run())
