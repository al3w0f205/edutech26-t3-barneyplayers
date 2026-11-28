from uuid import uuid4

import httpx
import pytest

from app.core.security import Principal, create_token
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
