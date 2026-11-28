from datetime import date, timedelta
from uuid import uuid4

import httpx
import pytest

from app.api.v1 import statements as statements_api
from app.core.config import get_settings
from app.core.security import Principal, create_token
from app.core.time import real_today
from app.main import app


@pytest.mark.asyncio
async def test_health() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_upload_requires_auth() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post("/api/v1/receipts", data={"family_id": "not-a-uuid"})
    assert response.status_code in (401, 422)


@pytest.mark.asyncio
async def test_rector_panel_rejects_guardian() -> None:
    token = create_token(Principal(uuid4(), uuid4(), "GUARDIAN", uuid4()))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get(
            "/api/v1/reports/rector-panel", headers={"Authorization": f"Bearer {token}"}
        )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_policy_simulation_is_for_direction_only_and_validates_input() -> None:
    school = uuid4()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1/reports"
    ) as client:

        async def get(role: str, query: str = "") -> int:
            token = create_token(Principal(uuid4(), school, role))
            response = await client.get(
                f"/policy-simulation{query}", headers={"Authorization": f"Bearer {token}"}
            )
            return response.status_code

        assert await get("COLECTURIA") == 403
        assert await get("DIRECCION", "?descuento=0.5") == 422
        assert await get("DIRECCION", "?cobertura=AZUL") == 422
        assert await get("DIRECCION") == 404  # no es el colegio de la demo


@pytest.mark.asyncio
async def test_plan_simulation_is_for_direction_only_and_validates_input() -> None:
    school = uuid4()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1/reports"
    ) as client:

        async def get(role: str, query: str = "") -> int:
            token = create_token(Principal(uuid4(), school, role))
            response = await client.get(
                f"/plan-simulation{query}", headers={"Authorization": f"Bearer {token}"}
            )
            return response.status_code

        assert await get("COLECTURIA") == 403
        assert await get("DIRECCION", "?pct=0.9") == 422
        assert await get("DIRECCION", "?aceptacion=0") == 422
        assert await get("DIRECCION") == 404  # no es el colegio de la demo


@pytest.mark.asyncio
async def test_bank_movement_and_demo_statements_validate_role_and_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    school = uuid4()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1/statements"
    ) as client:

        async def post(role: str, path: str, body: object | None = None) -> int:
            token = create_token(Principal(uuid4(), school, role))
            headers = {
                "Authorization": f"Bearer {token}",
                "Idempotency-Key": str(uuid4()),
                "X-CSRF-Protection": "1",
            }
            response = await client.post(path, json=body, headers=headers)
            return response.status_code

        good = {"bank": "Banco Pichincha", "reference": "123", "date": "2026-01-27", "amount": "1"}
        assert await post("DIRECCION", "/movement", good) == 403
        assert await post("COLECTURIA", "/movement", {**good, "amount": "-5"}) == 422
        assert await post("COLECTURIA", "/movement", {**good, "reference": "=CMD()"}) == 422
        assert await post("COLECTURIA", "/movement", {**good, "date": "2999-01-01"}) == 400

        # Con la fecha de negocio de la demo en enero, una transferencia real de hoy se acepta.
        async def imported(*_: object) -> dict[str, object]:
            return {"inserted": 1, "duplicates_ignored": 0, "matched_now": 0}

        monkeypatch.setattr(statements_api, "import_and_reconcile", imported)
        monkeypatch.setattr(get_settings(), "business_date", date(2026, 1, 28))
        today = real_today().isoformat()
        assert await post("COLECTURIA", "/movement", {**good, "date": today}) == 200
        monday = (real_today() + timedelta(days=2)).isoformat()  # fecha valor de un sábado
        assert await post("COLECTURIA", "/movement", {**good, "date": monday}) == 200
        assert await post("DIRECCION", "/demo/dia1") == 403
        assert await post("COLECTURIA", "/demo/dia3") == 422
        assert await post("COLECTURIA", "/demo/dia1") == 404  # no es el colegio de la demo


@pytest.mark.asyncio
async def test_staff_receipt_loading_endpoints_are_for_collections_only() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1"
    ) as client:

        async def get(role: str, path: str) -> int:
            token = create_token(Principal(uuid4(), uuid4(), role, uuid4()))
            response = await client.get(path, headers={"Authorization": f"Bearer {token}"})
            return response.status_code

        assert await get("GUARDIAN", "/families/lookup?q=REP-205") == 403
        assert await get("DIRECCION", "/families/lookup?q=REP-205") == 403
        assert await get("COLECTURIA", "/families/lookup?q=R") == 422
        assert await get("GUARDIAN", f"/receipts/{uuid4()}/analysis") == 403


@pytest.mark.asyncio
async def test_retry_ocr_is_for_collections_only() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1"
    ) as client:
        token = create_token(Principal(uuid4(), uuid4(), "GUARDIAN", uuid4()))
        response = await client.post(
            f"/receipts/{uuid4()}/retry-ocr",
            headers={"Authorization": f"Bearer {token}", "X-CSRF-Protection": "1"},
        )
    assert response.status_code == 403
