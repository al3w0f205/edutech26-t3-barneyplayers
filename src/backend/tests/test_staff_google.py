import json
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.api.v1 import auth
from app.core.config import Settings
from app.core.errors import AppError
from app.services import staff_google


@pytest.mark.asyncio
async def test_google_requires_signed_token_and_expected_workspace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        google_client_id="synthetic-client",
        google_client_secret="synthetic-secret",
        google_workspace_domain="school.example",
        google_redirect_uri="https://school.example/api/v1/auth/google/callback",
    )
    monkeypatch.setattr(staff_google, "get_settings", lambda: settings)
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    keys = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key()))
    keys["kid"] = "test-key"
    now = datetime.now(UTC)
    claims = {
        "iss": "https://accounts.google.com",
        "aud": "synthetic-client",
        "sub": "staff-subject",
        "email": "staff@school.example",
        "email_verified": True,
        "hd": "school.example",
        "nonce": "expected",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }

    def reply(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            token = jwt.encode(claims, private, algorithm="RS256", headers={"kid": "test-key"})
            return httpx.Response(200, json={"id_token": token})
        return httpx.Response(200, json={"keys": [keys]})

    client_type = httpx.AsyncClient
    monkeypatch.setattr(
        staff_google.httpx,
        "AsyncClient",
        lambda **kwargs: client_type(transport=httpx.MockTransport(reply), **kwargs),
    )
    assert await staff_google.google_identity("code", "expected", "verifier") == (
        "staff-subject",
        "staff@school.example",
    )
    with pytest.raises(AppError):
        await staff_google.google_identity("code", "different-nonce", "verifier")
    claims["hd"] = "another.example"
    with pytest.raises(AppError):
        await staff_google.google_identity("code", "expected", "verifier")


@pytest.mark.parametrize(
    ("email", "hosted", "required", "allowed"),
    [
        ("staff@gmail.com", None, "", True),
        ("staff@school.example", "school.example", "", True),
        ("staff@school.example", None, "", False),
        ("staff@gmail.com", None, "school.example", False),
        ("staff@school.example", "school.example", "school.example", True),
        ("staff@other.example", "other.example", "school.example", False),
    ],
)
def test_google_domain_rule(email: str, hosted: str | None, required: str, allowed: bool) -> None:
    assert staff_google.allowed_domain(email, hosted, required) is allowed


def test_google_error_returns_to_login() -> None:
    response = auth.google_error(AppError(403, "GOOGLE_STAFF_NOT_AUTHORIZED", "No autorizada"))
    assert response.status_code == 303
    assert response.headers["location"] == "/login?error=GOOGLE_STAFF_NOT_AUTHORIZED"
