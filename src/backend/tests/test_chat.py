from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import Principal
from app.ports.llm import FakeLlmProvider, LlmReply
from app.services import chat


def test_projection_uses_readable_labels_and_keeps_scoring_values() -> None:
    tool = {
        "resto_del_anio": {
            "facturacion_usd": "200678.75",
            "no_cobrado_usd": "17256.55",
            "pct_cobrado": 91.4,
        }
    }
    answer = chat.projection_answer(tool)
    assert "91,4 %" in answer
    assert "**Total previsto de pensiones:** USD 200.678,75" in answer
    assert "**Monto que podría quedar pendiente:** USD 17.256,55" in answer
    assert "Pueden cambiar con nuevos pagos" in answer
    assert "todavía no está disponible" in chat.projection_answer(None)


@pytest.mark.asyncio
async def test_staff_contacts_show_five_complete_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    tool = AsyncMock(
        return_value={
            "familias": [
                {
                    "representante_codigo": f"REP-{index:03}",
                    "por_que": "Dos pensiones vencidas; hubo atrasos recientes; otro detalle",
                }
                for index in range(1, 8)
            ]
        }
    )
    monkeypatch.setattr(chat.ml, "chatbot_tool", tool)
    monkeypatch.setattr(chat.Store, "review_count", AsyncMock(return_value=0))
    principal = Principal(uuid4(), uuid4(), "COLECTURIA")
    answer, context = await chat.staff_overview(AsyncSession(), principal, "familias a contactar")
    assert len(context["familias_a_contactar_en_orden_de_prioridad"]) == 7  # type: ignore[arg-type]
    assert "5. **REP-005**. Dos pensiones vencidas." in answer
    assert "REP-006" not in answer
    assert "otro detalle" not in answer
    assert tool.await_args is not None
    assert tool.await_args.args[1] == principal.school_id


@pytest.mark.asyncio
async def test_staff_review_uses_exact_count_without_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chat.Store, "review_count", AsyncMock(return_value=243))
    monkeypatch.setattr(chat.Store, "audit", Mock())
    provider = FakeLlmProvider()
    principal = Principal(uuid4(), uuid4(), "COLECTURIA")
    async with AsyncSession() as session:
        reply = await chat.chat_reply(
            session, principal, "Comprobantes en revisión", None, provider
        )
    assert "**243 comprobantes por revisar.**" in str(reply["answer"])
    assert provider.calls == []


@pytest.mark.asyncio
async def test_truncated_provider_reply_keeps_verified_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat.Store, "reserve_chat_budget", AsyncMock(return_value=True))
    monkeypatch.setattr(chat.Store, "audit", Mock())
    monkeypatch.setattr(
        chat,
        "guardian_context",
        AsyncMock(return_value=("Saldo por pagar: USD 25,00.", {"verified": True})),
    )
    provider = Mock()
    provider.complete = AsyncMock(return_value=LlmReply("El saldo es", 20, 320, truncated=True))
    guardian = Principal(uuid4(), uuid4(), "GUARDIAN", uuid4())
    async with AsyncSession() as session:
        reply = await chat.chat_reply(session, guardian, "¿Cuánto debo?", None, provider)
    assert reply["answer"] == "Saldo por pagar: USD 25,00."
    assert reply["model"] == "determinista"
    assert reply["output_tokens"] == 320


@pytest.mark.asyncio
async def test_staff_free_question_goes_to_llm_with_verified_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tool = AsyncMock(
        return_value={"familias": [{"representante_codigo": "REP-205", "por_que": "Cuatro meses"}]}
    )
    monkeypatch.setattr(chat.ml, "chatbot_tool", tool)
    monkeypatch.setattr(chat.Store, "review_count", AsyncMock(return_value=3))
    monkeypatch.setattr(chat.Store, "reserve_chat_budget", AsyncMock(return_value=True))
    monkeypatch.setattr(chat.Store, "audit", Mock())
    provider = Mock()
    provider.complete = AsyncMock(return_value=LlmReply("La más morosa es REP-205.", 50, 12))
    principal = Principal(uuid4(), uuid4(), "COLECTURIA")
    async with AsyncSession() as session:
        reply = await chat.chat_reply(
            session, principal, "cuál es la familia más morosa", None, provider
        )
    assert reply["answer"] == "La más morosa es REP-205."
    assert reply["model"] != "determinista"
    sent = provider.complete.await_args.args[1]
    assert "REP-205" in sent and "comprobantes_por_revisar" in sent
