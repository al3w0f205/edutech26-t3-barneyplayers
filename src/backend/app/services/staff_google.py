import base64
import hashlib
import json
import secrets
from urllib.parse import urlencode, urlparse
from uuid import UUID

import httpx
import jwt
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.models.tables import AppUser
from app.repositories.auth_state import fingerprint

OIDC_COOKIE = "edumatch_google_state"


def configuration() -> Settings:
    settings = get_settings()
    redirect = urlparse(settings.google_redirect_uri)
    local = settings.app_env == "development" and redirect.hostname in {"localhost", "127.0.0.1"}
    if (
        not all((settings.google_client_id, settings.google_client_secret))
        or (redirect.scheme != "https" and not (local and redirect.scheme == "http"))
        or not redirect.hostname
        or redirect.path != "/api/v1/auth/google/callback"
        or redirect.query
        or redirect.fragment
        or redirect.username
    ):
        raise AppError(503, "GOOGLE_UNAVAILABLE", "Inicio con Google no configurado")
    return settings


async def begin_google(session: AsyncSession, school: UUID) -> tuple[str, str]:
    settings = configuration()
    raw, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    )
    await session.execute(
        text("""
            INSERT INTO staff_auth_challenge (token_hash, kind, payload, expires_at)
            VALUES (:token, 'google', CAST(:payload AS jsonb), now() + interval '5 minutes')
        """),
        {
            "token": fingerprint(raw),
            "payload": json.dumps({"school": str(school), "nonce": nonce, "verifier": verifier}),
        },
    )
    domain = settings.google_workspace_domain
    params = urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": settings.google_redirect_uri,
            "response_type": "code",
            "scope": "openid email",
            "state": raw,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            **({"hd": domain} if domain else {"prompt": "select_account"}),
        }
    )
    return raw, f"https://accounts.google.com/o/oauth2/v2/auth?{params}"


async def consume_google(session: AsyncSession, raw: str) -> tuple[UUID, str, str]:
    payload = await session.scalar(
        text("""
            DELETE FROM staff_auth_challenge WHERE token_hash = :token AND kind = 'google'
            AND expires_at > now() RETURNING payload
        """),
        {"token": fingerprint(raw)},
    )
    if not isinstance(payload, dict):
        raise AppError(400, "GOOGLE_STATE_INVALID", "Vuelve a iniciar sesión con Google")
    return UUID(payload["school"]), str(payload["nonce"]), str(payload["verifier"])


def allowed_domain(email: str, hosted: object, required: str) -> bool:
    """Con dominio configurado exige ese Workspace; sin él, Gmail o cualquier Workspace.

    En ambos casos la cuenta debe existir antes en app_user (staff_google_user).
    """
    if required:
        return hosted == required
    return email.lower().endswith("@gmail.com") or bool(hosted)


async def google_identity(code: str, nonce: str, verifier: str) -> tuple[str, str]:
    settings = configuration()
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "code_verifier": verifier,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "redirect_uri": settings.google_redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            response.raise_for_status()
            token = response.json()["id_token"]
            kid = jwt.get_unverified_header(token)["kid"]
            keys = await client.get("https://www.googleapis.com/oauth2/v3/certs")
            keys.raise_for_status()
            key = next(item for item in keys.json()["keys"] if item["kid"] == kid)
        claims = jwt.decode(
            token,
            jwt.PyJWK.from_dict(key, algorithm="RS256"),
            algorithms=["RS256"],
            audience=settings.google_client_id,
            issuer=("https://accounts.google.com", "accounts.google.com"),
            leeway=30,
            options={"require": ["iss", "aud", "exp", "iat", "sub", "nonce"]},
        )
        email = claims["email"]
        subject = claims["sub"]
        if (
            claims["nonce"] != nonce
            or claims.get("email_verified") is not True
            or claims.get("azp", settings.google_client_id) != settings.google_client_id
            or not isinstance(email, str)
            or len(email) > 250
            or not isinstance(subject, str)
            or not 0 < len(subject) <= 255
            or not allowed_domain(email, claims.get("hd"), settings.google_workspace_domain)
        ):
            raise ValueError("Identidad de Google no permitida")
        return subject, email.lower()
    except (httpx.HTTPError, jwt.PyJWTError, KeyError, TypeError, ValueError, StopIteration) as exc:
        raise AppError(401, "GOOGLE_LOGIN_FAILED", "No se pudo iniciar sesión con Google") from exc


async def staff_google_user(
    session: AsyncSession, school: UUID, subject: str, email: str
) -> AppUser:
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"google:{school}:{subject}"},
    )
    linked = await session.scalar(
        text(
            "SELECT user_id FROM staff_google_identity WHERE school_id = :school AND subject = :sub"
        ),
        {"school": school, "sub": subject},
    )
    identity_filter = AppUser.id == linked if linked else AppUser.email == email
    user = await session.scalar(
        select(AppUser)
        .where(AppUser.school_id == school, AppUser.disabled.is_(False), identity_filter)
        .with_for_update()
    )
    if user is None or user.email.lower() != email:
        raise AppError(403, "GOOGLE_STAFF_NOT_AUTHORIZED", "La cuenta no está autorizada")
    if not linked:
        inserted = await session.scalar(
            text("""
                INSERT INTO staff_google_identity (user_id, school_id, subject)
                VALUES (:user, :school, :sub) ON CONFLICT DO NOTHING RETURNING user_id
            """),
            {"user": user.id, "school": school, "sub": subject},
        )
        if inserted is None:
            raise AppError(403, "GOOGLE_STAFF_NOT_AUTHORIZED", "La cuenta no está autorizada")
    return user
