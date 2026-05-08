from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


class TestCreateUser:
    async def test_creates_user(
        self, client: AsyncClient, sample_user_payload: dict[str, Any]
    ) -> None:
        response = await client.post("/api/v1/users", json=sample_user_payload)

        assert response.status_code == 201
        body = response.json()
        assert body["username"] == sample_user_payload["username"]
        assert body["email"] == sample_user_payload["email"]
        assert body["role"] == "user"
        assert body["active"] is True
        assert "id" in body
        assert "created_at" in body
        assert "updated_at" in body

    async def test_rejects_missing_api_key(
        self, client: AsyncClient, sample_user_payload: dict[str, Any]
    ) -> None:
        client.headers.pop("X-API-Key", None)
        response = await client.post("/api/v1/users", json=sample_user_payload)
        assert response.status_code == 401

    async def test_rejects_wrong_api_key(
        self, client: AsyncClient, sample_user_payload: dict[str, Any]
    ) -> None:
        client.headers["X-API-Key"] = "wrong"
        response = await client.post("/api/v1/users", json=sample_user_payload)
        assert response.status_code == 401

    async def test_rejects_invalid_email(
        self, client: AsyncClient, sample_user_payload: dict[str, Any]
    ) -> None:
        sample_user_payload["email"] = "not-an-email"
        response = await client.post("/api/v1/users", json=sample_user_payload)
        assert response.status_code == 422

    async def test_rejects_short_username(
        self, client: AsyncClient, sample_user_payload: dict[str, Any]
    ) -> None:
        sample_user_payload["username"] = "ab"
        response = await client.post("/api/v1/users", json=sample_user_payload)
        assert response.status_code == 422

    async def test_rejects_invalid_role(
        self, client: AsyncClient, sample_user_payload: dict[str, Any]
    ) -> None:
        sample_user_payload["role"] = "superuser"
        response = await client.post("/api/v1/users", json=sample_user_payload)
        assert response.status_code == 422

    async def test_returns_409_on_duplicate_username(
        self, client: AsyncClient, sample_user_payload: dict[str, Any]
    ) -> None:
        await client.post("/api/v1/users", json=sample_user_payload)
        sample_user_payload["email"] = "different@example.com"
        response = await client.post("/api/v1/users", json=sample_user_payload)
        assert response.status_code == 409
        assert response.json()["code"] == "username_already_exists"

    async def test_returns_409_on_duplicate_email(
        self, client: AsyncClient, sample_user_payload: dict[str, Any]
    ) -> None:
        await client.post("/api/v1/users", json=sample_user_payload)
        sample_user_payload["username"] = "jdoe2"
        response = await client.post("/api/v1/users", json=sample_user_payload)
        assert response.status_code == 409
        assert response.json()["code"] == "email_already_exists"


class TestGetUser:
    async def test_retrieves_existing_user(
        self, client: AsyncClient, sample_user_payload: dict[str, Any]
    ) -> None:
        created = (await client.post("/api/v1/users", json=sample_user_payload)).json()

        response = await client.get(f"/api/v1/users/{created['id']}")

        assert response.status_code == 200
        assert response.json()["id"] == created["id"]

    async def test_returns_404_for_unknown_user(self, client: AsyncClient) -> None:
        response = await client.get(f"/api/v1/users/{uuid4()}")
        assert response.status_code == 404
        assert response.json()["code"] == "user_not_found"

    async def test_returns_422_for_invalid_uuid(self, client: AsyncClient) -> None:
        response = await client.get("/api/v1/users/not-a-uuid")
        assert response.status_code == 422


class TestListUsers:
    async def test_returns_paginated_envelope(self, client: AsyncClient) -> None:
        for i in range(3):
            await client.post(
                "/api/v1/users",
                json={
                    "username": f"usr{i}",
                    "email": f"u{i}@example.com",
                    "first_name": "First",
                    "last_name": "Last",
                },
            )

        response = await client.get("/api/v1/users")
        assert response.status_code == 200
        body = response.json()
        assert body["total"] == 3
        assert len(body["items"]) == 3
        assert body["limit"] == 50
        assert body["offset"] == 0

    async def test_filters_by_role(self, client: AsyncClient) -> None:
        await client.post(
            "/api/v1/users",
            json={
                "username": "admin1",
                "email": "admin1@example.com",
                "first_name": "A",
                "last_name": "D",
                "role": "admin",
            },
        )
        await client.post(
            "/api/v1/users",
            json={
                "username": "user1",
                "email": "user1@example.com",
                "first_name": "U",
                "last_name": "S",
                "role": "user",
            },
        )

        response = await client.get("/api/v1/users", params={"role": "admin"})
        body = response.json()
        assert body["total"] == 1
        assert body["items"][0]["role"] == "admin"

    async def test_pagination_limit_offset(self, client: AsyncClient) -> None:
        for i in range(5):
            await client.post(
                "/api/v1/users",
                json={
                    "username": f"usrx{i}",
                    "email": f"x{i}@example.com",
                    "first_name": "F",
                    "last_name": "L",
                },
            )

        response = await client.get("/api/v1/users", params={"limit": 2, "offset": 2})
        body = response.json()
        assert body["total"] == 5
        assert len(body["items"]) == 2
        assert body["limit"] == 2
        assert body["offset"] == 2


class TestUpdateUser:
    async def test_partial_update(
        self, client: AsyncClient, sample_user_payload: dict[str, Any]
    ) -> None:
        created = (await client.post("/api/v1/users", json=sample_user_payload)).json()

        response = await client.patch(
            f"/api/v1/users/{created['id']}",
            json={"first_name": "Janet", "active": False},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["first_name"] == "Janet"
        assert body["active"] is False
        assert body["last_name"] == sample_user_payload["last_name"]

    async def test_returns_404_when_missing(self, client: AsyncClient) -> None:
        response = await client.patch(f"/api/v1/users/{uuid4()}", json={"first_name": "X"})
        assert response.status_code == 404

    async def test_returns_409_on_username_conflict(self, client: AsyncClient) -> None:
        a = (
            await client.post(
                "/api/v1/users",
                json={
                    "username": "alice",
                    "email": "a@example.com",
                    "first_name": "A",
                    "last_name": "L",
                },
            )
        ).json()
        await client.post(
            "/api/v1/users",
            json={
                "username": "bob",
                "email": "b@example.com",
                "first_name": "B",
                "last_name": "L",
            },
        )

        response = await client.patch(f"/api/v1/users/{a['id']}", json={"username": "bob"})
        assert response.status_code == 409


class TestDeleteUser:
    async def test_deletes_existing_user(
        self, client: AsyncClient, sample_user_payload: dict[str, Any]
    ) -> None:
        created = (await client.post("/api/v1/users", json=sample_user_payload)).json()

        response = await client.delete(f"/api/v1/users/{created['id']}")
        assert response.status_code == 204

        response = await client.get(f"/api/v1/users/{created['id']}")
        assert response.status_code == 404

    async def test_returns_404_when_missing(self, client: AsyncClient) -> None:
        response = await client.delete(f"/api/v1/users/{uuid4()}")
        assert response.status_code == 404


class TestHealth:
    async def test_health_open(self, client: AsyncClient) -> None:
        client.headers.pop("X-API-Key", None)
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"

    async def test_ready_checks_db(self, client: AsyncClient) -> None:
        response = await client.get("/ready")
        assert response.status_code == 200
        assert response.json()["status"] == "ready"
