import secrets
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import (
    SESSION_COOKIE,
    Principal,
    authenticate_user,
    create_token,
    current_principal,
    issue_guardian_link,
    password_hash_async,
    redeem_guardian_link,
    require_csrf,
    require_roles,
)
from app.repositories.auth_state import (
    clear_failures,
    hit,
    lock_account,
    revoke_session,
    revoke_user_sessions,
    save_session,
    staff_access_user,
)

router = APIRouter(tags=["auth"])
log = structlog.get_logger()


class LoginInput(BaseModel):
    school_id: UUID
    email: str = Field(min_length=3, max_length=250)
    password: str = Field(min_length=1, max_length=512)


class GuardianLinkInput(BaseModel):
    guardian_id: UUID


class GuardianTokenInput(BaseModel):
    token: str = Field(min_length=1, max_length=128)


class StaffAccessInput(BaseModel):
    token: str = Field(min_length=43, max_length=128)
    password: str = Field(min_length=15, max_length=128)


async def limit(request: Request, session: AsyncSession, endpoint: str) -> None:
    ip = request.client.host if request.client else "unknown"
    settings = get_settings()
    async with session.begin():
        total, retry = await hit(session, f"global:{endpoint}", 60)
        limited = total > settings.auth_global_per_minute
        if not limited:
            count, retry = await hit(session, f"ip:{endpoint}:{ip}", 60)
            limited = count > settings.auth_ip_per_minute
    if limited:
        log.info("auth_rate_limited", endpoint=endpoint)
        raise AppError(429, "RATE_LIMITED", "Demasiados intentos; intente más tarde", retry)


async def staff_login(
    data: LoginInput, request: Request, session: AsyncSession
) -> tuple[Principal, str]:
    await limit(request, session, "staff")
    settings = get_settings()
    key = f"staff:{data.school_id}:{data.email.strip().casefold()}"
    principal = None
    raw = secrets.token_urlsafe(32)
    async with session.begin():
        retry = await lock_account(session, key, settings.auth_account_failures)
        if retry:
            raise AppError(429, "RATE_LIMITED", "Demasiados intentos; intente más tarde", retry)
        try:
            principal = await authenticate_user(
                session, data.school_id, data.email.strip(), data.password
            )
        except AppError as exc:
            if exc.code != "INVALID_CREDENTIALS":
                raise
            await hit(
                session, key, settings.auth_pause_minutes * 60, settings.auth_account_failures
            )
        else:
            await clear_failures(session, key)
            await save_session(
                session,
                raw,
                principal.id,
                principal.school_id,
                principal.role,
                settings.jwt_minutes,
            )
    log.info("staff_login", outcome="success" if principal else "failure")
    if principal is None:
        raise AppError(401, "INVALID_CREDENTIALS", "Credenciales incorrectas")
    return principal, raw


@router.post("/auth/login")
async def login(
    data: LoginInput,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    principal, raw = await staff_login(data, request, session)
    response.headers["Cache-Control"] = "no-store"
    return {"access_token": create_token(principal, raw), "token_type": "bearer"}


@router.post("/auth/session")
async def login_session(
    data: LoginInput,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    require_csrf(request)
    _, raw = await staff_login(data, request, session)
    response.set_cookie(
        SESSION_COOKIE,
        raw,
        httponly=True,
        secure=get_settings().app_env != "development",
        samesite="lax",
        max_age=get_settings().jwt_minutes * 60,
    )
    response.headers["Cache-Control"] = "no-store"
    return {"status": "authenticated"}


@router.post("/auth/logout")
async def logout(
    request: Request, response: Response, session: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    require_csrf(request)
    if raw := request.cookies.get(SESSION_COOKIE):
        async with session.begin():
            await revoke_session(session, raw)
    response.delete_cookie(SESSION_COOKIE)
    return {"status": "signed_out"}


@router.post("/auth/staff-access")
async def complete_staff_access(
    data: StaffAccessInput, request: Request, session: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    require_csrf(request)
    await limit(request, session, "staff-access")
    async with session.begin():
        user = await staff_access_user(session, data.token)
        if user is None:
            raise AppError(400, "INVALID_ACCESS_LINK", "Enlace inválido o vencido")
        user.password_hash = await password_hash_async(data.password)
        await revoke_user_sessions(session, user.id)
    log.info("staff_password_changed", outcome="success")
    return {"status": "password_set"}


@router.post("/auth/guardian-link")
async def guardian_link(
    data: GuardianLinkInput,
    principal: Principal = Depends(require_roles("COLECTURIA", "ADMIN")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    async with session.begin():
        token = await issue_guardian_link(session, principal.school_id, data.guardian_id)
    return {"token": token}


@router.post("/auth/guardian-token")
async def guardian_token(
    data: GuardianTokenInput,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    await limit(request, session, "guardian")
    async with session.begin():
        principal = await redeem_guardian_link(session, data.token)
    return {"access_token": create_token(principal), "token_type": "bearer"}


@router.get("/me")
async def me(principal: Principal = Depends(current_principal)) -> dict[str, str | None]:
    return {
        "id": str(principal.id),
        "school_id": str(principal.school_id),
        "role": principal.role,
        "family_id": str(principal.family_id) if principal.family_id else None,
    }
