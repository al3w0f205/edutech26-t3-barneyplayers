import secrets
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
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
from app.repositories.store import Store
from app.services.staff_google import (
    OIDC_COOKIE,
    begin_google,
    consume_google,
    google_identity,
    staff_google_user,
)
from app.services.staff_mfa import MFA_COOKIE, begin_mfa, send_mfa_email, verify_mfa

router = APIRouter(tags=["auth"])
log = structlog.get_logger()


class LoginInput(BaseModel):
    school_id: UUID
    email: str = Field(min_length=3, max_length=250)
    password: str = Field(min_length=1, max_length=512)


class GuardianLinkInput(BaseModel):
    """Por UUID o por el código del representante (REP-###) que colecturía ya conoce."""

    guardian_id: UUID | None = None
    guardian_code: str | None = Field(default=None, pattern=r"^REP-\d{3,6}$")


class GuardianTokenInput(BaseModel):
    token: str = Field(min_length=1, max_length=128)


class StaffAccessInput(BaseModel):
    token: str = Field(min_length=43, max_length=128)
    password: str = Field(min_length=15, max_length=128)


class MfaInput(BaseModel):
    app_code: str = Field(pattern=r"^[0-9]{6}$")
    email_code: str = Field(pattern=r"^[0-9]{8}$")


def auth_cookie(response: Response, name: str, value: str, ttl: int) -> None:
    response.set_cookie(
        name,
        value,
        httponly=True,
        secure=get_settings().app_env != "development",
        samesite="lax",
        max_age=ttl,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"


async def start_staff_session(
    session: AsyncSession, principal: Principal
) -> tuple[str, tuple[str, str, str] | None]:
    challenge = await begin_mfa(session, principal.id)
    if challenge:
        return "", challenge
    raw = secrets.token_urlsafe(32)
    await save_session(
        session, raw, principal.id, principal.school_id, principal.role, get_settings().jwt_minutes
    )
    return raw, None


async def deliver_challenge(response: Response, challenge: tuple[str, str, str]) -> None:
    raw, code, recipient = challenge
    await send_mfa_email(code, recipient)
    auth_cookie(response, MFA_COOKIE, raw, 300)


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
) -> tuple[Principal, str, tuple[str, str, str] | None]:
    await limit(request, session, "staff")
    settings = get_settings()
    key = f"staff:{data.school_id}:{data.email.strip().casefold()}"
    principal = None
    raw = ""
    challenge = None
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
            raw, challenge = await start_staff_session(session, principal)
    log.info("staff_login", outcome="success" if principal else "failure")
    if principal is None:
        raise AppError(401, "INVALID_CREDENTIALS", "Credenciales incorrectas")
    return principal, raw, challenge


@router.post("/auth/login")
async def login(
    data: LoginInput,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    principal, raw, challenge = await staff_login(data, request, session)
    if challenge:
        require_csrf(request)
        await deliver_challenge(response, challenge)
        response.status_code = 202
        return {"status": "mfa_required"}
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
    _, raw, challenge = await staff_login(data, request, session)
    if challenge:
        await deliver_challenge(response, challenge)
        response.status_code = 202
        return {"status": "mfa_required"}
    auth_cookie(response, SESSION_COOKIE, raw, get_settings().jwt_minutes * 60)
    return {"status": "authenticated"}


@router.get("/auth/google/start")
async def google_start(
    school_id: UUID, request: Request, session: AsyncSession = Depends(get_session)
) -> RedirectResponse:
    try:
        await limit(request, session, "google")
        async with session.begin():
            raw, redirect = await begin_google(session, school_id)
    except AppError as exc:
        return google_error(exc)
    response = RedirectResponse(redirect, status_code=303)
    auth_cookie(response, OIDC_COOKIE, raw, 300)
    return response


@router.get("/auth/google/callback")
async def google_callback(
    request: Request,
    code: str = "",
    state: str = "",
    session: AsyncSession = Depends(get_session),
) -> RedirectResponse:
    try:
        return await finish_google(request, code, state, session)
    except AppError as exc:
        return google_error(exc)


def google_error(exc: AppError) -> RedirectResponse:
    """El navegador llega aquí navegando: vuelve al login en vez de mostrar JSON."""
    log.info("google_login_failed", code=exc.code)
    response = RedirectResponse(f"/login?error={exc.code}", status_code=303)
    return response


async def finish_google(
    request: Request, code: str, state: str, session: AsyncSession
) -> RedirectResponse:
    await limit(request, session, "google-callback")
    cookie = request.cookies.get(OIDC_COOKIE, "")
    if len(state) != 43 or not secrets.compare_digest(cookie, state) or not 0 < len(code) <= 4096:
        raise AppError(400, "GOOGLE_STATE_INVALID", "Vuelve a iniciar sesión con Google")
    async with session.begin():
        school, nonce, verifier = await consume_google(session, state)
    subject, email = await google_identity(code, nonce, verifier)
    async with session.begin():
        user = await staff_google_user(session, school, subject, email)
        raw, challenge = await start_staff_session(session, Principal(user.id, school, user.role))
    response = RedirectResponse("/login?mfa=1" if challenge else "/login?google=1", status_code=303)
    response.delete_cookie(OIDC_COOKIE)
    if challenge:
        await deliver_challenge(response, challenge)
    else:
        auth_cookie(response, SESSION_COOKIE, raw, get_settings().jwt_minutes * 60)
    return response


@router.post("/auth/mfa/verify")
async def mfa_verify(
    data: MfaInput,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    require_csrf(request)
    await limit(request, session, "mfa")
    challenge = request.cookies.get(MFA_COOKIE, "")
    async with session.begin():
        raw = await verify_mfa(session, challenge, data.app_code, data.email_code)
    if raw is None:
        raise AppError(401, "MFA_INVALID", "Códigos inválidos o vencidos")
    auth_cookie(response, SESSION_COOKIE, raw, get_settings().jwt_minutes * 60)
    response.delete_cookie(MFA_COOKIE)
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
        guardian_id = data.guardian_id
        if guardian_id is None and data.guardian_code:
            guardian = await Store(session, principal.school_id).guardian_by_code(
                data.guardian_code
            )
            if guardian is None:
                raise AppError(404, "GUARDIAN_NOT_FOUND", "Representante no encontrado")
            guardian_id = guardian.id
        if guardian_id is None:
            raise AppError(422, "GUARDIAN_REQUIRED", "Indique guardian_id o guardian_code")
        token = await issue_guardian_link(session, principal.school_id, guardian_id)
    return {"token": token, "guardian_id": str(guardian_id)}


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
