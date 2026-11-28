import asyncio
import smtplib
from email.message import EmailMessage

import structlog

from app.core.config import get_settings

log = structlog.get_logger()


def recipient_allowed(recipient: str, allowed: str) -> bool:
    """Vacío = sin restricción. Si no, el correo va en la lista o termina en un `@dominio`."""
    rules = {rule.strip().lower() for rule in allowed.split(",") if rule.strip()}
    if not rules:
        return True
    email = recipient.strip().lower()
    return email in rules or any(rule.startswith("@") and email.endswith(rule) for rule in rules)


class SmtpEmailNotifier:
    async def send(self, recipient: str, subject: str, body: str) -> None:
        settings = get_settings()
        if not settings.smtp_host or not settings.smtp_from:
            raise RuntimeError("SMTP no configurado")
        if not recipient_allowed(recipient, settings.smtp_allowed_recipients):
            # Se descarta sin reintentar: no es una falla del envío.
            log.info("email_skipped_not_allowed")
            return
        message = EmailMessage()
        message["From"] = settings.smtp_from
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)

        def deliver() -> None:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
                if settings.smtp_starttls:
                    smtp.starttls()
                if settings.smtp_user:
                    smtp.login(settings.smtp_user, settings.smtp_password)
                smtp.send_message(message)

        await asyncio.to_thread(deliver)
