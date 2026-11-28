from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.deepseek import DeepSeekProvider
from app.core.database import get_session
from app.core.security import Principal, current_principal
from app.services.chat import chat_reply

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatInput(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    family_id: UUID | None = None


@router.post("")
async def chat(
    data: ChatInput,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str | int]:
    return await chat_reply(session, principal, data.message, data.family_id, DeepSeekProvider())
