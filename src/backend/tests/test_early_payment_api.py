from collections.abc import AsyncIterator, Iterator
from datetime import date
from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.security import Principal, create_token
from app.domain.early_payment import EarlyPaymentQuote
from app.main import app
from app.models.tables import Charge, SchoolSettings
from app.repositories.store import Store
from app.schemas.receipts import ResolveInput
from app.services import early_payment, family_chat

URL = "/api/v1/settings/early-payment"
GOOD = {
    "enabled": True,
    "discount_pct": "4.00",
    "days_before_due": 7,
    "concepts": [" pension ", "matricula", "PENSION"],
    "require_no_overdue": False,
    "auto_reconcile": True,
}


def school_settings(school_id: UUID, **overrides: Any) -> SchoolSettings:
    values: dict[str, Any] = {
        "id": uuid4(),
        "school_id": school_id,
        "early_payment_enabled": True,
        "early_payment_discount_pct": Decimal("3.00"),
        "early_payment_days_before_due": 5,
        "early_payment_concepts": ["PENSION"],
        "early_payment_require_no_overdue": True,
        "early_payment_auto_reconcile": False,
    }
    values.update(overrides)
    return SchoolSettings(**values)


@pytest.fixture
def fake_store(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """Sesión sin base y Store con fakes en memoria; nada toca PostgreSQL."""

    async def session() -> AsyncIterator[AsyncSession]:
        async with AsyncSession() as unbound:
            yield unbound

    state: dict[str, Any] = {"settings": None, "saved": None}

    async def settings(self: Store) -> SchoolSettings:
        if state["settings"] is None:
            state["settings"] = school_settings(self.school_id)
        result: SchoolSettings = state["settings"]
        return result

    state["audit"] = Mock()
    state["record"] = Mock()
    state["idempotency"] = AsyncMock(side_effect=lambda *_: state["saved"])
    monkeypatch.setattr(Store, "settings", settings)
    monkeypatch.setattr(Store, "idempotency", state["idempotency"])
    monkeypatch.setattr(Store, "flush", AsyncMock())
    monkeypatch.setattr(Store, "audit", state["audit"])
    monkeypatch.setattr(Store, "record_idempotency", state["record"])
    app.dependency_overrides[get_session] = session
    try:
        yield state
    finally:
        app.dependency_overrides.pop(get_session, None)


def auth(role: str, school: UUID, key: str | None = None) -> dict[str, str]:
    token = create_token(Principal(uuid4(), school, role, uuid4() if role == "GUARDIAN" else None))
    headers = {"Authorization": f"Bearer {token}"}
    if key is not None:
        headers["Idempotency-Key"] = key
    return headers


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.mark.asyncio
async def test_read_early_payment_is_for_staff_only(fake_store: dict[str, Any]) -> None:
    school = uuid4()
    async with client() as http:
        for role in ("COLECTURIA", "DIRECCION", "ADMIN"):
            response = await http.get(URL, headers=auth(role, school))
            assert response.status_code == 200, role
            assert response.json() == {
                "enabled": True,
                "discount_pct": "3.00",
                "days_before_due": 5,
                "concepts": ["PENSION"],
                "require_no_overdue": True,
                "auto_reconcile": False,
            }
        guardian = await http.get(URL, headers=auth("GUARDIAN", school))
        anonymous = await http.get(URL)
    assert guardian.status_code == 403
    assert guardian.json()["code"] == "FORBIDDEN"
    assert anonymous.status_code == 401


@pytest.mark.asyncio
async def test_update_early_payment_is_for_direction_and_admin(
    fake_store: dict[str, Any],
) -> None:
    school = uuid4()
    async with client() as http:
        for role in ("COLECTURIA", "GUARDIAN"):
            response = await http.put(URL, json=GOOD, headers=auth(role, school, str(uuid4())))
            assert response.status_code == 403, role
            assert response.json()["code"] == "FORBIDDEN"
        fake_store["record"].assert_not_called()
        for role in ("DIRECCION", "ADMIN"):
            response = await http.put(URL, json=GOOD, headers=auth(role, school, str(uuid4())))
            assert response.status_code == 200, role
    assert response.json() == {
        "enabled": True,
        "discount_pct": "4.00",
        "days_before_due": 7,
        "concepts": ["PENSION", "MATRICULA"],  # normalizados y sin duplicados
        "require_no_overdue": False,
        "auto_reconcile": True,
    }
    stored: SchoolSettings = fake_store["settings"]
    assert stored.early_payment_discount_pct == Decimal("4.00")
    assert stored.early_payment_concepts == ["PENSION", "MATRICULA"]
    assert fake_store["audit"].call_count == 2
    audit_call = fake_store["audit"].call_args
    assert audit_call.args[:3] == ("school_settings", stored.id, "early_payment_updated")
    assert audit_call.kwargs["payload"]["after"]["discount_pct"] == "4.00"


@pytest.mark.asyncio
async def test_update_requires_idempotency_key_and_replays_saved_response(
    fake_store: dict[str, Any],
) -> None:
    school = uuid4()
    async with client() as http:
        missing = await http.put(URL, json=GOOD, headers=auth("DIRECCION", school))
        empty = await http.put(URL, json=GOOD, headers=auth("DIRECCION", school, ""))
        fake_store["saved"] = {"replayed": True}
        replay = await http.put(URL, json=GOOD, headers=auth("DIRECCION", school, "k-1"))
    for response in (missing, empty):
        assert response.status_code == 400
        assert response.headers["content-type"].startswith("application/problem+json")
        assert response.json()["code"] == "IDEMPOTENCY_KEY_REQUIRED"
    assert replay.status_code == 200
    assert replay.json() == {"replayed": True}
    fake_store["idempotency"].assert_awaited_once()
    assert fake_store["idempotency"].await_args.args[-2:] == ("early_payment_settings", "k-1")
    fake_store["audit"].assert_not_called()
    fake_store["record"].assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [
        {"discount_pct": "50.01"},
        {"discount_pct": "-1"},
        {"days_before_due": 0},
        {"days_before_due": 26},
        {"concepts": []},
        {"concepts": ["  ", ""]},
        {"concepts": [f"C{index}" for index in range(11)]},
    ],
)
async def test_update_validates_policy_bounds(
    fake_store: dict[str, Any], change: dict[str, object]
) -> None:
    async with client() as http:
        response = await http.put(
            URL, json={**GOOD, **change}, headers=auth("DIRECCION", uuid4(), str(uuid4()))
        )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    fake_store["record"].assert_not_called()


@pytest.mark.asyncio
async def test_update_accepts_policy_limits(fake_store: dict[str, Any]) -> None:
    body = {**GOOD, "discount_pct": "50", "days_before_due": 25, "concepts": ["pension"]}
    async with client() as http:
        response = await http.put(URL, json=body, headers=auth("ADMIN", uuid4(), str(uuid4())))
    assert response.status_code == 200
    assert response.json()["days_before_due"] == 25
    assert Decimal(response.json()["discount_pct"]) == Decimal("50")


def test_resolve_input_early_payment_ids_default_and_limit() -> None:
    assert ResolveInput(action="approve").apply_early_payment_charge_ids == []
    ids = [uuid4() for _ in range(20)]
    assert ResolveInput(action="approve", apply_early_payment_charge_ids=ids)
    with pytest.raises(ValidationError):
        ResolveInput(action="approve", apply_early_payment_charge_ids=[*ids, uuid4()])


def test_policy_and_settings_view_from_in_memory_settings() -> None:
    settings = school_settings(
        uuid4(),
        early_payment_discount_pct=Decimal("2.50"),
        early_payment_concepts=None,
        early_payment_auto_reconcile=True,
    )
    policy = early_payment.policy_from_settings(settings)
    assert policy.discount_pct == Decimal("2.50")
    assert policy.concepts == ()
    assert policy.auto_reconcile is True
    view = early_payment.settings_view(settings)
    assert view == {
        "enabled": True,
        "discount_pct": "2.50",
        "days_before_due": 5,
        "concepts": [],
        "require_no_overdue": True,
        "auto_reconcile": True,
    }


def test_quote_view_formats_decimals_as_strings_and_date_iso() -> None:
    quote = EarlyPaymentQuote(
        True,
        "ELIGIBLE",
        Decimal("200.00"),
        Decimal("3.00"),
        Decimal("6.00"),
        Decimal("194.00"),
        date(2026, 2, 5),
    )
    assert early_payment.quote_view(quote) == {
        "eligible": True,
        "reason_code": "ELIGIBLE",
        "discount_pct": "3.00",
        "discount_usd": "6.00",
        "net_usd": "194.00",
        "cutoff_date": "2026-02-05",
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "message", ["¿Tengo PRONTO PAGO este mes?", "quiero un descuento", "¿puedo pagar antes?"]
)
async def test_family_chat_routes_to_early_payment(
    monkeypatch: pytest.MonkeyPatch, message: str
) -> None:
    school = uuid4()
    charge = Charge(
        id=uuid4(),
        school_id=school,
        concept="PENSION",
        period="2026-02",
        due_date=date(2026, 2, 10),
        amount=Decimal("200.00"),
    )
    monkeypatch.setattr(
        Store, "open_charges", AsyncMock(return_value=[(charge, Decimal("200.00"))])
    )
    monkeypatch.setattr(Store, "settings", AsyncMock(return_value=school_settings(school)))
    monkeypatch.setattr(Store, "charges_in_current_plans", AsyncMock(return_value=set()))
    monkeypatch.setattr(Store, "overdue_charge_ids_as_of", AsyncMock(return_value=set()))
    monkeypatch.setattr(family_chat, "today_guayaquil", lambda: date(2026, 2, 3))
    principal = Principal(uuid4(), school, "GUARDIAN", uuid4())
    async with AsyncSession() as session:
        answer = await family_chat.family_answer(session, principal, message, None)
    assert answer["intent"] == "early_payment"
    assert "05/02/2026" in str(answer["answer"])
    assert answer["charges"] == [
        {
            "charge_id": str(charge.id),
            "period": "2026-02",
            "eligible": True,
            "reason_code": "ELIGIBLE",
            "discount_pct": "3.00",
            "discount_usd": "6.00",
            "net_usd": "194.00",
            "cutoff_date": "2026-02-05",
        }
    ]


@pytest.mark.asyncio
async def test_family_chat_early_payment_explains_rejection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    school = uuid4()
    charge = Charge(
        id=uuid4(),
        school_id=school,
        concept="PENSION",
        period="2026-02",
        due_date=date(2026, 2, 10),
        amount=Decimal("200.00"),
    )
    monkeypatch.setattr(
        Store, "open_charges", AsyncMock(return_value=[(charge, Decimal("200.00"))])
    )
    monkeypatch.setattr(Store, "settings", AsyncMock(return_value=school_settings(school)))
    monkeypatch.setattr(Store, "charges_in_current_plans", AsyncMock(return_value=set()))
    monkeypatch.setattr(Store, "overdue_charge_ids_as_of", AsyncMock(return_value=set()))
    monkeypatch.setattr(family_chat, "today_guayaquil", lambda: date(2026, 2, 6))
    principal = Principal(uuid4(), school, "GUARDIAN", uuid4())
    async with AsyncSession() as session:
        answer = await family_chat.family_answer(session, principal, "pronto pago", None)
    assert answer["intent"] == "early_payment"
    assert answer["reason_code"] == "PAST_CUTOFF"
    assert answer["answer"] == family_chat.EARLY_PAYMENT_REASONS["PAST_CUTOFF"]
