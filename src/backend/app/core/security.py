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
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.time import now_utc
from app.models.tables import AppUser, Guardian, GuardianAccessToken

password_hasher = PasswordHasher()


@dataclass(frozen=True)
class Principal:
    id: UUID
    school_id: UUID
    role: str
    family_id: UUID | None = None


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def create_token(principal: Principal) -> str:
    now = now_utc()
    payload = {
        "sub": str(principal.id),
        "school_id": str(principal.school_id),
        "role": principal.role,
        "family_id": str(principal.family_id) if principal.family_id else None,
        "iat": now,
        "exp": now + timedelta(minutes=get_settings().jwt_minutes),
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


async def current_principal(authorization: str | None = Header(default=None)) -> Principal:
    if not authorization or not authorization.startswith("Bearer "):
        raise AppError(401, "AUTH_REQUIRED", "Se requiere autenticación")
    return decode_token(authorization[7:])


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
        select(AppUser).where(AppUser.school_id == school_id, AppUser.email == email)
    )
    user = result.scalar_one_or_none()
    if user is None or not verify_password(user.password_hash, password):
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
