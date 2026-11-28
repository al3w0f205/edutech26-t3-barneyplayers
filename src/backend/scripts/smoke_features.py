"""Exercise plans and chat with synthetic data and a fake LLM."""

import asyncio
from uuid import uuid4

from app.core.database import session_factory
from app.core.security import Principal
from app.ports.llm import FakeLlmProvider
from app.services.chat import chat_reply
from app.services.payment_plans import create_plan, options
from scripts.seed import SCHOOL_ID, stable_id


async def run() -> None:
    family_id = stable_id("family", "REP-013")
    guardian = Principal(uuid4(), SCHOOL_ID, "GUARDIAN", family_id)
    fake = FakeLlmProvider("Su saldo está disponible en el portal.")
    async with session_factory() as session:
        response = await chat_reply(session, guardian, "¿Cuál es mi saldo?", None, fake)
        assert response["answer"] == fake.text
        assert len(fake.calls) == 1
        assert "REP-013" in fake.calls[0][1]
    async with session_factory() as session:
        available = await options(session, SCHOOL_ID, family_id)
        assert available
    key = f"smoke-plan-{uuid4()}"
    async with session_factory() as session:
        first = await create_plan(
            session, SCHOOL_ID, family_id, len(available[0].installments), "smoke", key
        )
    async with session_factory() as session:
        second = await create_plan(
            session, SCHOOL_ID, family_id, len(available[0].installments), "smoke", key
        )
    assert first.id == second.id
    print("Chat falso y plan idempotente verificados")


if __name__ == "__main__":
    asyncio.run(run())
