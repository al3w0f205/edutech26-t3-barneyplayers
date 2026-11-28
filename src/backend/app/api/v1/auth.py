from collections import defaultdict, deque
from datetime import datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import (
    Principal,
    authenticate_user,
    create_token,
    current_principal,
    issue_guardian_link,
    redeem_guardian_link,
    require_roles,
)
from app.core.time import now_utc

router = APIRouter(tags=["auth"])
attempts: dict[str, deque[datetime]] = defaultdict(deque)


class LoginInput(BaseModel):
    school_id: UUID
    email: str
    password: str


class GuardianLinkInput(BaseModel):
    guardian_id: UUID


class GuardianTokenInput(BaseModel):
    token: str


def limit(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    queue = attempts[ip]
    now = now_utc()
    while queue and queue[0] < now - timedelta(minutes=15):
        queue.popleft()
    if len(queue) >= 5:
        raise AppError(429, "RATE_LIMITED", "Demasiados intentos; intente más tarde")
    queue.append(now)


@router.post("/auth/login")
async def login(
    data: LoginInput, request: Request, session: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    limit(request)
    principal = await authenticate_user(session, data.school_id, data.email, data.password)
    return {"access_token": create_token(principal), "token_type": "bearer"}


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
    limit(request)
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
