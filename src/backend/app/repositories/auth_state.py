import hashlib
import hmac
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.tables import AppUser


def fingerprint(value: str) -> str:
    return hmac.new(get_settings().jwt_secret.encode(), value.encode(), hashlib.sha256).hexdigest()


async def hit(session: AsyncSession, key: str, seconds: int, pause_at: int = 0) -> tuple[int, int]:
    result = await session.execute(
        text("""
            INSERT INTO auth_limit (bucket, attempts, expires_at)
            VALUES (:key, 1, now() + :seconds * interval '1 second')
            ON CONFLICT (bucket) DO UPDATE SET
                attempts = CASE WHEN auth_limit.expires_at <= now() THEN 1
                    ELSE auth_limit.attempts + 1 END,
                expires_at = CASE WHEN auth_limit.expires_at <= now()
                    OR auth_limit.attempts + 1 = :pause_at THEN excluded.expires_at
                    ELSE auth_limit.expires_at END
            RETURNING attempts, GREATEST(1, ceil(extract(epoch FROM expires_at - now())))::int
        """),
        {"key": fingerprint(key), "seconds": seconds, "pause_at": pause_at},
    )
    count, retry = result.one().t
    return int(count), int(retry)


async def lock_account(session: AsyncSession, key: str, maximum: int) -> int:
    hashed = fingerprint(key)
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": hashed}
    )
    retry = await session.scalar(
        text("""
            SELECT GREATEST(1, ceil(extract(epoch FROM expires_at - now())))::int
            FROM auth_limit WHERE bucket = :key AND attempts >= :maximum
            AND expires_at > now()
        """),
        {"key": hashed, "maximum": maximum},
    )
    return int(retry or 0)


async def clear_failures(session: AsyncSession, key: str) -> None:
    await session.execute(
        text("DELETE FROM auth_limit WHERE bucket = :key"), {"key": fingerprint(key)}
    )


async def save_session(
    session: AsyncSession,
    raw: str,
    user: UUID,
    school: UUID,
    role: str,
    minutes: int,
    mfa_verified: bool = False,
) -> None:
    await session.execute(
        text("""
            INSERT INTO auth_session
                (token_hash, user_id, school_id, role, expires_at, mfa_verified)
            VALUES (:token, :user_id, :school, :role, now() + :minutes * interval '1 minute', :mfa)
        """),
        {
            "token": fingerprint(raw),
            "user_id": user,
            "school": school,
            "role": role,
            "minutes": minutes,
            "mfa": mfa_verified,
        },
    )


async def session_user(session: AsyncSession, raw: str) -> AppUser | None:
    query = text("""
        SELECT app_user.* FROM auth_session
        JOIN app_user ON app_user.id = auth_session.user_id
            AND app_user.school_id = auth_session.school_id
            AND app_user.role = auth_session.role
        WHERE auth_session.token_hash = :token AND auth_session.expires_at > now()
            AND NOT app_user.disabled
            AND (auth_session.mfa_verified OR NOT :required)
    """)
    user = await session.scalar(
        select(AppUser)
        .from_statement(query)
        .params(token=fingerprint(raw), required=get_settings().staff_mfa_required)
    )
    return user if isinstance(user, AppUser) else None


async def revoke_session(session: AsyncSession, raw: str) -> None:
    await session.execute(
        text("DELETE FROM auth_session WHERE token_hash = :token"), {"token": fingerprint(raw)}
    )


async def issue_staff_access(session: AsyncSession, user_id: UUID, raw: str) -> None:
    await session.execute(
        text("DELETE FROM staff_access_link WHERE user_id = :user"), {"user": user_id}
    )
    await session.execute(
        text("""
            INSERT INTO staff_access_link (token_hash, user_id, expires_at)
            VALUES (:token, :user, now() + interval '30 minutes')
        """),
        {"token": fingerprint(raw), "user": user_id},
    )


async def staff_access_user(session: AsyncSession, raw: str) -> AppUser | None:
    token = fingerprint(raw)
    user_id = await session.scalar(
        text(
            "SELECT user_id FROM staff_access_link WHERE token_hash = :token AND expires_at > now()"
        ),
        {"token": token},
    )
    if user_id is None:
        return None
    user = await session.scalar(
        select(AppUser).where(AppUser.id == user_id, AppUser.disabled.is_(False)).with_for_update()
    )
    if user is None:
        return None
    used = await session.scalar(
        text("""
            DELETE FROM staff_access_link WHERE token_hash = :token AND expires_at > now()
            RETURNING user_id
        """),
        {"token": token},
    )
    return user if used is not None else None


async def revoke_user_sessions(session: AsyncSession, user_id: UUID) -> None:
    await session.execute(text("DELETE FROM auth_session WHERE user_id = :user"), {"user": user_id})
    await session.execute(
        text("DELETE FROM staff_auth_challenge WHERE user_id = :user"), {"user": user_id}
    )


async def purge_expired_auth_state(session: AsyncSession) -> None:
    await session.execute(text("DELETE FROM staff_auth_challenge WHERE expires_at <= now()"))
    await session.execute(text("DELETE FROM auth_limit WHERE expires_at <= now()"))
    await session.execute(text("DELETE FROM auth_session WHERE expires_at <= now()"))
    await session.execute(text("DELETE FROM staff_access_link WHERE expires_at <= now()"))
