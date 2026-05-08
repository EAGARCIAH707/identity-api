"""Error-handler envelope tests.

These tests build a tiny FastAPI app with `register_exception_handlers`
applied and routes that raise on demand. We hit them via httpx ASGI
transport to assert envelope shapes (code, detail, field, request_id)
without touching DB or persistence at all.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import IntegrityError

from src.api.error_handlers import register_exception_handlers
from src.api.middleware import RequestContextMiddleware
from src.domain.exceptions import (
    EmailAlreadyExists,
    InvalidEmail,
    InvalidUserData,
    InvalidUsername,
    UsernameAlreadyExists,
    UserNotFound,
)


def _make_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    @app.get("/raise/not-found")
    async def _r_not_found() -> None:
        raise UserNotFound(uuid4())

    @app.get("/raise/username-conflict")
    async def _r_uconf() -> None:
        raise UsernameAlreadyExists("alice")

    @app.get("/raise/email-conflict")
    async def _r_econf() -> None:
        raise EmailAlreadyExists("a@b.com")

    @app.get("/raise/invalid-email")
    async def _r_invalid_email() -> None:
        raise InvalidEmail("bad email", value="not-an-email")

    @app.get("/raise/invalid-username")
    async def _r_invalid_username() -> None:
        raise InvalidUsername("bad username", value="..bad..")

    @app.get("/raise/invalid-generic")
    async def _r_invalid_generic() -> None:
        raise InvalidUserData("missing required field")

    @app.get("/raise/integrity")
    async def _r_integrity() -> None:
        raise IntegrityError(statement="SELECT 1", params={}, orig=Exception("dup"))

    @app.get("/raise/unexpected")
    async def _r_unexpected() -> None:
        raise RuntimeError("something blew up")

    return app


@pytest_asyncio.fixture
async def http() -> AsyncIterator[AsyncClient]:
    app = _make_app()
    # raise_app_exceptions=False lets Starlette's ServerErrorMiddleware run
    # the registered Exception handler instead of re-raising into the test.
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as ac:
        yield ac


pytestmark = pytest.mark.asyncio


async def test_user_not_found_returns_404_with_code(http: AsyncClient) -> None:
    r = await http.get("/raise/not-found")
    assert r.status_code == 404
    body = r.json()
    assert body["code"] == "user_not_found"
    assert "not found" in body["detail"].lower()


async def test_username_conflict_returns_409(http: AsyncClient) -> None:
    r = await http.get("/raise/username-conflict")
    assert r.status_code == 409
    assert r.json()["code"] == "username_already_exists"


async def test_email_conflict_returns_409(http: AsyncClient) -> None:
    r = await http.get("/raise/email-conflict")
    assert r.status_code == 409
    assert r.json()["code"] == "email_already_exists"


async def test_invalid_email_carries_field_and_value(http: AsyncClient) -> None:
    r = await http.get("/raise/invalid-email")
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "invalid_user_data"
    assert body["field"] == "email"
    assert body["value"] == "not-an-email"


async def test_invalid_username_carries_field_and_value(http: AsyncClient) -> None:
    r = await http.get("/raise/invalid-username")
    assert r.status_code == 422
    body = r.json()
    assert body["field"] == "username"
    assert body["value"] == "..bad.."


async def test_generic_invalid_user_data_omits_field(http: AsyncClient) -> None:
    r = await http.get("/raise/invalid-generic")
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "invalid_user_data"
    assert "field" not in body


async def test_integrity_error_returns_409_without_db_details(
    http: AsyncClient,
) -> None:
    r = await http.get("/raise/integrity")
    assert r.status_code == 409
    body = r.json()
    assert body["code"] == "integrity_violation"
    # Don't leak DB driver fragments to the client.
    assert "SELECT" not in body["detail"]
    assert "duplicate" not in body["detail"].lower()


async def test_unexpected_exception_returns_500_with_envelope(
    http: AsyncClient,
) -> None:
    r = await http.get("/raise/unexpected")
    assert r.status_code == 500
    body = r.json()
    assert body["code"] == "internal_error"
    assert body["detail"] == "Internal server error"
    # No stacktrace leaked.
    assert "RuntimeError" not in body["detail"]
    assert "something blew up" not in body["detail"]
    # request_id propagated from middleware.
    assert "request_id" in body
