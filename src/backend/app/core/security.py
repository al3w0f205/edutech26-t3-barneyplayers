import asyncio
import hashlib
import hmac
import secrets
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_session
from app.core.errors import AppError
from app.core.time import now_utc
from app.models.tables import AppUser, Guardian, GuardianAccessToken
from app.repositories.auth_state import session_user

password_hasher = PasswordHasher()
dummy_hash = password_hasher.hash(secrets.token_urlsafe(32))
password_slots = asyncio.Semaphore(2)
SESSION_COOKIE = "edumatch_session"


@dataclass(frozen=True)
class Principal:
    id: UUID
    school_id: UUID
    role: str
    family_id: UUID | None = None


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


async def password_hash_async(password: str) -> str:
    try:
        await asyncio.wait_for(password_slots.acquire(), timeout=1)
    except TimeoutError as exc:
        raise AppError(503, "AUTH_BUSY", "Intenta de nuevo en unos segundos") from exc
    try:
        return await asyncio.to_thread(hash_password, password)
    finally:
        password_slots.release()


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def create_token(principal: Principal, session_id: str | None = None) -> str:
    now = now_utc()
    payload = {
        "sub": str(principal.id),
        "school_id": str(principal.school_id),
        "role": principal.role,
        "family_id": str(principal.family_id) if principal.family_id else None,
        "iat": now,
        "exp": now + timedelta(minutes=get_settings().jwt_minutes),
        "sid": session_id,
    }
    return jwt.encode(payload, get_settings().jwt_secret, algorithm="HS256")


def decode_token(token: str) -> Principal:
    try:
        payload = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
        return Principal(
            id=UUID(payload["sub"]),
            school_id=UUID(payload["school_id"]),
            role=payload["role"],
            family_id=UUID(payload["family_id"]) if payload.get("family_id") else None,
        )
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise AppError(401, "INVALID_TOKEN", "Token inválido o vencido") from exc


def require_csrf(request: Request) -> None:
    origins = {origin.strip() for origin in get_settings().cors_origins.split(",")}
    if (
        request.headers.get("origin") not in origins
        or request.headers.get("x-csrf-protection") != "1"
    ):
        raise AppError(403, "CSRF_REQUIRED", "No se pudo verificar el origen de la solicitud")


async def current_principal(
    request: Request,
    authorization: str | None = Header(default=None),
    session: AsyncSession = Depends(get_session),
) -> Principal:
    raw = request.cookies.get(SESSION_COOKIE)
    if authorization is not None:
        if not authorization.startswith("Bearer "):
            raise AppError(401, "AUTH_REQUIRED", "Se requiere autenticación")
        token = authorization[7:]
        principal = decode_token(token)
        sid = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"]).get("sid")
        if sid is None:
            if get_settings().staff_mfa_required and principal.role != "GUARDIAN":
                raise AppError(401, "INVALID_TOKEN", "Inicia sesión de nuevo")
            return principal
        if not isinstance(sid, str):
            raise AppError(401, "INVALID_TOKEN", "Sesión inválida o vencida")
        raw = sid
    elif raw:
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            require_csrf(request)
    else:
        raise AppError(401, "AUTH_REQUIRED", "Se requiere autenticación")
    user = await session_user(session, raw)
    active = Principal(user.id, user.school_id, user.role) if user else None
    await session.rollback()
    if active is None:
        raise AppError(401, "INVALID_TOKEN", "Sesión inválida o vencida")
    request.state.staff_session = raw
    return active


def require_roles(*roles: str) -> Callable[..., Coroutine[Any, Any, Principal]]:
    async def dependency(principal: Principal = Depends(current_principal)) -> Principal:
        if principal.role not in roles:
            raise AppError(403, "FORBIDDEN", "No tiene permiso para esta operación")
        return principal

    return dependency


def require_family(principal: Principal, family_id: UUID) -> None:
    if principal.role == "GUARDIAN" and principal.family_id != family_id:
        raise AppError(403, "FAMILY_FORBIDDEN", "No puede acceder a esta familia")


async def service_principal(
    request: Request,
    x_api_key: str | None = Header(default=None),
    x_timestamp: str | None = Header(default=None),
    x_signature: str | None = Header(default=None),
) -> Principal:
    settings = get_settings()
    if not x_api_key or not secrets.compare_digest(x_api_key, settings.service_api_key):
        raise AppError(401, "SERVICE_AUTH_FAILED", "Credencial de servicio inválida")
    try:
        timestamp = int(x_timestamp or "")
    except ValueError as exc:
        raise AppError(401, "SERVICE_AUTH_FAILED", "Marca de tiempo inválida") from exc
    if abs(now_utc().timestamp() - timestamp) > 300:
        raise AppError(401, "SERVICE_AUTH_FAILED", "Firma vencida")
    body = await request.body()
    school_header = request.headers.get("X-School-Id")
    if not school_header:
        raise AppError(401, "SERVICE_AUTH_FAILED", "Falta X-School-Id")
    expected = hmac.new(
        settings.webhook_hmac_secret.encode(),
        f"{timestamp}.{school_header}.".encode() + body,
        hashlib.sha256,
    ).hexdigest()
    if not x_signature or not secrets.compare_digest(expected, x_signature.removeprefix("sha256=")):
        raise AppError(401, "SERVICE_AUTH_FAILED", "Firma inválida")
    try:
        school_id = UUID(school_header)
    except ValueError as exc:
        raise AppError(401, "SERVICE_AUTH_FAILED", "Colegio inválido") from exc
    return Principal(id=school_id, school_id=school_id, role="SERVICE")


async def authenticate_user(
    session: AsyncSession, school_id: UUID, email: str, password: str
) -> Principal:
    result = await session.execute(
        select(AppUser)
        .where(AppUser.school_id == school_id, AppUser.email == email)
        .with_for_update()
    )
    user = result.scalar_one_or_none()
    try:
        await asyncio.wait_for(password_slots.acquire(), timeout=1)
    except TimeoutError as exc:
        raise AppError(503, "AUTH_BUSY", "Intenta de nuevo en unos segundos") from exc
    try:
        valid = await asyncio.to_thread(
            verify_password, user.password_hash if user else dummy_hash, password
        )
    finally:
        password_slots.release()
    if user is None or user.disabled or not valid:
        raise AppError(401, "INVALID_CREDENTIALS", "Credenciales incorrectas")
    return Principal(user.id, user.school_id, user.role)


async def issue_guardian_link(session: AsyncSession, school_id: UUID, guardian_id: UUID) -> str:
    guardian = await session.scalar(
        select(Guardian).where(Guardian.school_id == school_id, Guardian.id == guardian_id)
    )
    if guardian is None:
        raise AppError(404, "GUARDIAN_NOT_FOUND", "Representante no encontrado")
    raw = secrets.token_urlsafe(32)
    session.add(
        GuardianAccessToken(
            school_id=school_id,
            guardian_id=guardian_id,
            token_hash=hashlib.sha256(raw.encode()).hexdigest(),
            expires_at=now_utc() + timedelta(minutes=15),
        )
    )
    return raw


async def redeem_guardian_link(session: AsyncSession, raw: str) -> Principal:
    token_hash = hashlib.sha256(raw.encode()).hexdigest()
    record = await session.scalar(
        select(GuardianAccessToken)
        .where(GuardianAccessToken.token_hash == token_hash)
        .with_for_update()
    )
    if record is None or record.used_at or record.expires_at < now_utc():
        raise AppError(401, "INVALID_GUARDIAN_LINK", "Enlace inválido o vencido")
    guardian = await session.scalar(
        select(Guardian).where(
            Guardian.school_id == record.school_id, Guardian.id == record.guardian_id
        )
    )
    if guardian is None:
        raise AppError(401, "INVALID_GUARDIAN_LINK", "Enlace inválido")
    record.used_at = now_utc()
    return Principal(guardian.id, guardian.school_id, "GUARDIAN", guardian.family_id)
