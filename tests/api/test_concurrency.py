"""End-to-end concurrency tests through the HTTP layer.

Two concurrent POSTs with the same username (or email) must produce exactly
one 201 and one 409 — never a 500. This exercises the full happy path:
HTTP → use case pre-check → repository INSERT → IntegrityError translation
in the adapter → exception handler → 409 response. Runs against the shared
session-scoped Postgres container — real MVCC is required for this test to
mean anything.
"""

from __future__ import annotations

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from src.api.app import create_app
from src.infrastructure.config.settings import Settings
from src.infrastructure.persistence.sqlalchemy.session import Database
from tests.conftest import TEST_API_KEY

pytestmark = pytest.mark.asyncio


def _payload(username: str, email: str) -> dict[str, object]:
    return {
        "username": username,
        "email": email,
        "first_name": "Race",
        "last_name": "Cond",
        "role": "user",
        "active": True,
    }


async def _post(
    settings: Settings, database: Database, payload: dict[str, object]
) -> tuple[int, dict[str, object]]:
    app = create_app(settings)
    app.state.database = database
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
        headers={"X-API-Key": TEST_API_KEY},
    ) as ac:
        resp = await ac.post("/api/v1/users", json=payload)
        return resp.status_code, resp.json()


async def test_concurrent_create_same_username_one_201_one_409(
    settings: Settings, database: Database
) -> None:
    p1 = _payload("dup_user", "a@example.com")
    p2 = _payload("dup_user", "b@example.com")

    (s1, b1), (s2, b2) = await asyncio.gather(
        _post(settings, database, p1),
        _post(settings, database, p2),
    )

    statuses = sorted([s1, s2])
    assert statuses == [201, 409], f"expected [201, 409], got {statuses}"

    losing_body = b1 if s1 == 409 else b2
    assert losing_body.get("code") == "username_already_exists"


async def test_concurrent_create_same_email_one_201_one_409(
    settings: Settings, database: Database
) -> None:
    p1 = _payload("user_a", "dup@example.com")
    p2 = _payload("user_b", "dup@example.com")

    (s1, b1), (s2, b2) = await asyncio.gather(
        _post(settings, database, p1),
        _post(settings, database, p2),
    )

    statuses = sorted([s1, s2])
    assert statuses == [201, 409], f"expected [201, 409], got {statuses}"

    losing_body = b1 if s1 == 409 else b2
    assert losing_body.get("code") == "email_already_exists"
