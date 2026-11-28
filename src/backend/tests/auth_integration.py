"""Authentication smoke test run against the migrated PostgreSQL test container."""

import asyncio
import os
from uuid import uuid4

import httpx

from app.main import app
from scripts.seed import SCHOOL_ID
from scripts.staff_access import manage


def client(ip: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=(ip, 1234)),
        base_url="http://test/api/v1",
    )


async def run() -> None:
    csrf = {"Origin": "http://localhost:5173", "X-CSRF-Protection": "1"}
    data = {
        "school_id": str(SCHOOL_ID),
        "email": "demo@example.test",
        "password": os.environ["SEED_ADMIN_PASSWORD"],
    }
    async with client("192.0.2.1") as browser, client("192.0.2.2") as legacy:
        assert (await browser.post("auth/session", json=data)).status_code == 403
        response = await browser.post("auth/session", json=data, headers=csrf)
        assert response.status_code == 200, response.text
        assert "httponly" in response.headers["set-cookie"].lower()
        assert "samesite=lax" in response.headers["set-cookie"].lower()
        assert (await browser.get("me")).json()["role"] == "ADMIN"
        cookie = browser.cookies.get("edumatch_session")
        assert cookie
        assert (await browser.post("auth/logout")).status_code == 403
        assert (await browser.post("auth/logout", headers=csrf)).status_code == 200
        replay = await legacy.get("me", headers={"Cookie": f"edumatch_session={cookie}"})
        assert replay.status_code == 401

        response = await legacy.post("auth/login", json=data)
        bearer = {"Authorization": f"Bearer {response.json()['access_token']}"}
        assert (await legacy.get("me", headers=bearer)).status_code == 200
        email = f"staff-{uuid4().hex}@example.test"
        invite = await manage("invite", SCHOOL_ID, email, "COLECTURIA")
        password = "synthetic-new-password-2026"
        redeemed = await browser.post(
            "auth/staff-access", json={"token": invite, "password": password}, headers=csrf
        )
        assert redeemed.status_code == 200, redeemed.text
        assert (
            await browser.post(
                "auth/staff-access", json={"token": invite, "password": password}, headers=csrf
            )
        ).status_code == 400
        new_data = {**data, "email": email, "password": password}
        response = await browser.post("auth/session", json=new_data, headers=csrf)
        assert response.status_code == 200, response.text
        await manage("role", SCHOOL_ID, email, "DIRECCION")
        assert (await browser.get("me")).status_code == 401

        wrong = {**data, "password": "incorrecta"}
        for _ in range(5):
            response = await browser.post("auth/login", json=wrong)
            assert response.status_code == 401, response.text
        blocked = await legacy.post("auth/login", json=data)
        assert blocked.status_code == 429 and int(blocked.headers["Retry-After"]) > 0
        unknown = await legacy.post("auth/login", json={**wrong, "email": "x' OR 'x'='x"})
        assert unknown.status_code == 401 and unknown.json()["code"] == "INVALID_CREDENTIALS"
        for _ in range(30):
            response = await browser.post("auth/guardian-token", json={"token": "synthetic"})
            assert response.status_code == 401, response.text
        limited = await browser.post("auth/guardian-token", json={"token": "synthetic"})
        assert limited.status_code == 429 and int(limited.headers["Retry-After"]) > 0


if __name__ == "__main__":
    asyncio.run(run())
