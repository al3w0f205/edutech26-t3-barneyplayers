"""Exercise both staff login methods against PostgreSQL with fake Google and SMTP."""

import asyncio
import os
import time
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

from cryptography.fernet import Fernet
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import session_factory
from app.services.staff_mfa import totp
from scripts.seed import SCHOOL_ID
from scripts.staff_access import manage
from tests.auth_integration import client


async def run() -> None:
    csrf = {"Origin": "http://localhost:5173", "X-CSRF-Protection": "1"}
    email = "demo@example.test"
    settings = get_settings()
    settings.google_client_id = "synthetic-client"
    settings.google_client_secret = "synthetic-secret"
    settings.google_workspace_domain = "example.test"
    settings.google_redirect_uri = "http://127.0.0.1/api/v1/auth/google/callback"
    settings.staff_mfa_encryption_key = Fernet.generate_key().decode()
    settings.staff_mfa_required = True
    secret = await manage("enroll-mfa", SCHOOL_ID, email, "")
    code = totp(secret, int(time.time()) // 30)
    with (
        patch("app.api.v1.auth.send_mfa_email", new_callable=AsyncMock) as send,
        patch("app.api.v1.auth.google_identity", new_callable=AsyncMock) as google,
    ):
        google.return_value = ("synthetic-sub", email)
        async with client("192.0.2.7") as browser:
            start = await browser.get("auth/google/start", params={"school_id": str(SCHOOL_ID)})
            assert start.status_code == 303, start.text
            query = parse_qs(urlparse(start.headers["location"]).query)
            assert query["code_challenge_method"] == ["S256"]
            wrong = await browser.get("auth/google/callback", params={"code": "mock", "state": "x"})
            assert wrong.headers["location"] == "/login?error=GOOGLE_STATE_INVALID"
            params = {"code": "mock", "state": query["state"][0]}
            callback = await browser.get("auth/google/callback", params=params)
            assert callback.status_code == 303, callback.text
            assert callback.headers["location"] == "/login?mfa=1"
            assert (await browser.get("me")).status_code == 401
            reused = await browser.get("auth/google/callback", params=params)
            assert reused.headers["location"] == "/login?error=GOOGLE_STATE_INVALID"
            assert send.await_args
            email_code, recipient = send.await_args.args
            assert recipient == email
            wrong_code = "00000000" if email_code != "00000000" else "00000001"
            mfa = "auth/mfa/verify"
            data = {"app_code": code, "email_code": wrong_code}
            assert (await browser.post(mfa, headers=csrf, json=data)).status_code == 401
            data["email_code"] = email_code
            assert (await browser.post(mfa, headers=csrf, json=data)).status_code == 200
            assert (await browser.get("me")).json()["role"] == "ADMIN"
            assert (await browser.post(mfa, headers=csrf, json=data)).status_code == 401
        password = os.environ["SEED_ADMIN_PASSWORD"]
        async with session_factory() as session, session.begin():
            await session.execute(text("UPDATE auth_limit SET expires_at = now()"))
        async with client("192.0.2.8") as browser:
            # A correct password for an enrolled account can never issue a Bearer token.
            result = await browser.post(
                "auth/login",
                headers=csrf,
                json={"email": email, "password": password, "school_id": str(SCHOOL_ID)},
            )
            assert result.status_code == 202, result.text
            assert "access_token" not in result.json()
            assert (await browser.get("me")).status_code == 401


if __name__ == "__main__":
    asyncio.run(run())
