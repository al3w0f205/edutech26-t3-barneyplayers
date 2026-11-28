import base64
import hmac
import json
import secrets
import smtplib
import struct
import time
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.smtp import SmtpEmailNotifier
from app.core.config import get_settings
from app.core.errors import AppError
from app.models.tables import AppUser
from app.repositories.auth_state import fingerprint, hit, revoke_user_sessions, save_session

MFA_COOKIE = "edumatch_mfa"


def cipher() -> Fernet:
    try:
        return Fernet(get_settings().staff_mfa_encryption_key.encode())
    except ValueError as exc:
        raise AppError(503, "MFA_UNAVAILABLE", "Verificación no configurada") from exc


def totp(secret: str, step: int) -> str:
    key = base64.b32decode(secret)
    value = hmac.digest(key, struct.pack(">Q", step), "sha1")
    offset = value[-1] & 15
    number = int.from_bytes(value[offset : offset + 4], "big") & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


async def enroll(session: AsyncSession, user_id: UUID) -> str:
    secret = base64.b32encode(secrets.token_bytes(20)).decode()
    encrypted = cipher().encrypt(secret.encode()).decode()
    await session.execute(
        text("""
            INSERT INTO staff_mfa_factor (user_id, encrypted_secret) VALUES (:user, :secret)
            ON CONFLICT (user_id) DO UPDATE SET encrypted_secret = excluded.encrypted_secret,
                last_step = -1
        """),
        {"user": user_id, "secret": encrypted},
    )
    await revoke_user_sessions(session, user_id)
    return secret


async def begin_mfa(session: AsyncSession, user_id: UUID) -> tuple[str, str, str] | None:
    user = await session.get(AppUser, user_id)
    if user is None or user.disabled:
        raise AppError(401, "INVALID_CREDENTIALS", "Credenciales incorrectas")
    secret = await session.scalar(
        text("SELECT encrypted_secret FROM staff_mfa_factor WHERE user_id = :user"),
        {"user": user_id},
    )
    if secret is None:
        if get_settings().staff_mfa_required:
            raise AppError(
                403, "MFA_ENROLLMENT_REQUIRED", "Contacta al administrador para activar MFA"
            )
        return None
    cipher()
    count, retry = await hit(session, f"mfa-mail:{user_id}", 60)
    if count > 1:
        raise AppError(429, "RATE_LIMITED", "Espera antes de pedir otro código", retry)
    raw, code = secrets.token_urlsafe(32), f"{secrets.randbelow(100_000_000):08d}"
    await session.execute(
        text("DELETE FROM staff_auth_challenge WHERE user_id = :user AND kind = 'mfa'"),
        {"user": user_id},
    )
    await session.execute(
        text("""
            INSERT INTO staff_auth_challenge (token_hash, kind, user_id, payload, expires_at)
            VALUES (:token, 'mfa', :user, CAST(:payload AS jsonb), now() + interval '5 minutes')
        """),
        {
            "token": fingerprint(raw),
            "user": user_id,
            "payload": json.dumps({"email_code": fingerprint(f"{raw}:{code}")}),
        },
    )
    return raw, code, user.email


async def send_mfa_email(code: str, recipient: str) -> None:
    try:
        await SmtpEmailNotifier().send(
            recipient,
            "EduMatch: código de acceso",
            f"Tu código de acceso a EduMatch es {code}. Vence en 5 minutos.",
        )
    except (OSError, RuntimeError, ValueError, smtplib.SMTPException) as exc:
        raise AppError(503, "MFA_EMAIL_UNAVAILABLE", "No se pudo enviar el código") from exc


async def verify_mfa(session: AsyncSession, raw: str, app_code: str, email_code: str) -> str | None:
    token = fingerprint(raw)
    user_id = await session.scalar(
        text("SELECT user_id FROM staff_auth_challenge WHERE token_hash = :token AND kind = 'mfa'"),
        {"token": token},
    )
    if user_id is None:
        return None
    user = await session.scalar(
        select(AppUser).where(AppUser.id == user_id, AppUser.disabled.is_(False)).with_for_update()
    )
    if user is None:
        return None
    challenge = await session.execute(
        text("""
            SELECT payload, attempts FROM staff_auth_challenge
            WHERE token_hash = :token AND expires_at > now() AND attempts < 5
            FOR UPDATE
        """),
        {"token": token},
    )
    row = challenge.one_or_none()
    if row is None:
        return None
    factor = await session.execute(
        text("SELECT encrypted_secret, last_step FROM staff_mfa_factor WHERE user_id = :user"),
        {"user": user.id},
    )
    enrolled = factor.one_or_none()
    if enrolled is None:
        return None
    try:
        secret = cipher().decrypt(enrolled.encrypted_secret.encode()).decode()
    except InvalidToken as exc:
        raise AppError(503, "MFA_UNAVAILABLE", "Verificación no configurada") from exc
    now = int(time.time()) // 30
    step = next(
        (
            i
            for i in (now, now - 1, now + 1)
            if i > enrolled.last_step and hmac.compare_digest(totp(secret, i), app_code)
        ),
        None,
    )
    if step is None or not hmac.compare_digest(
        row.payload["email_code"], fingerprint(f"{raw}:{email_code}")
    ):
        await session.execute(
            text(
                "UPDATE staff_auth_challenge SET attempts = attempts + 1 WHERE token_hash = :token"
            ),
            {"token": token},
        )
        return None
    await session.execute(
        text("UPDATE staff_mfa_factor SET last_step = :step WHERE user_id = :user"),
        {"step": step, "user": user.id},
    )
    await session.execute(
        text("DELETE FROM staff_auth_challenge WHERE token_hash = :token"), {"token": token}
    )
    session_id = secrets.token_urlsafe(32)
    await save_session(
        session,
        session_id,
        user.id,
        user.school_id,
        user.role,
        get_settings().jwt_minutes,
        mfa_verified=True,
    )
    return session_id
