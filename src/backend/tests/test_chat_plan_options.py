from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import Principal
from app.repositories.store import Store
from app.services import chat, ml


@pytest.mark.asyncio
async def test_chat_exposes_verified_plan_actions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Store, "audit", Mock())
    monkeypatch.setattr(
        chat,
        "guardian_context",
        AsyncMock(
            return_value=(
                "Plan sugerido sujeto a aprobación.",
                {
                    "plan_options": [{"opcion": "A", "texto": "Opción A: dos cuotas."}],
                    "two_part_payment": {"tipo": "PAGO_DIVIDIDO"},
                    "advice": ["Aparte un monto cada mes."],
                    "actions": ["SOLICITAR_PLAN_A", "SOLICITAR_PAGO_EN_DOS_PARTES"],
                },
            )
        ),
    )
    principal = Principal(uuid4(), uuid4(), "GUARDIAN", uuid4())
    async with AsyncSession() as session:
        result = await chat.chat_reply(session, principal, "No puedo pagar la cuota", None, None)
    assert result["plan_options"] == [{"opcion": "A", "texto": "Opción A: dos cuotas."}]
    assert result["actions"] == ["SOLICITAR_PLAN_A", "SOLICITAR_PAGO_EN_DOS_PARTES"]


@pytest.mark.asyncio
async def test_guardian_plan_checks_scoring_debt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Store, "family", AsyncMock(return_value=SimpleNamespace(code="REP-001")))
    monkeypatch.setattr(
        Store,
        "family_balance",
        AsyncMock(return_value=(Decimal("100.00"), Decimal("100.00"))),
    )
    monkeypatch.setattr(Store, "open_charges", AsyncMock(return_value=[]))
    monkeypatch.setattr(
        chat,
        "recommended",
        AsyncMock(
            return_value={
                "rationale": {"descripcion": "Dos pagos."},
                "installments": [{"due_date": "2026-12-10", "amount_usd": "50.00"}],
            }
        ),
    )
    scoring = AsyncMock(
        return_value={
            "deuda_pendiente_usd": "90.00",
            "opciones_para_ponerse_al_dia": [{"opcion": "A", "texto": "Monto no vigente"}],
            "acciones_disponibles": ["SOLICITAR_PLAN_A"],
        }
    )
    monkeypatch.setattr(ml, "chatbot_tool", scoring)
    family_id = uuid4()
    principal = Principal(uuid4(), uuid4(), "GUARDIAN", family_id)
    async with AsyncSession() as session:
        answer, context = await chat.guardian_context(
            session, principal, family_id, "no puedo pagar", "No puedo pagar"
        )
    assert "Monto no vigente" not in answer
    assert "plan_options" not in context
    assert scoring.await_args is not None
    assert scoring.await_args.args[1] == principal.school_id
    assert scoring.await_args.args[4] == {"representante_codigo": "REP-001"}
