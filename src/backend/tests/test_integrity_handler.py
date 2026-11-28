import pytest
from sqlalchemy.exc import IntegrityError
from starlette.requests import Request

from app.main import integrity_error_handler


@pytest.mark.asyncio
async def test_integrity_error_is_conflict_problem_without_db_details() -> None:
    request = Request({"type": "http", "method": "POST", "path": "/", "headers": []})
    error = IntegrityError("INSERT ...", {}, Exception("duplicate key REP-001"))
    response = await integrity_error_handler(request, error)
    assert response.status_code == 409
    assert response.media_type == "application/problem+json"
    body = bytes(response.body)
    assert b"CONCURRENT_CONFLICT" in body
    assert b"REP-001" not in body
