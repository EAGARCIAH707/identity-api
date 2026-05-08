from __future__ import annotations

import pytest

from src.application.use_cases.list_users import ListUsers
from src.domain.ports.user_repository import Page, UserFilters
from src.domain.value_objects.role import Role
from tests.builders import make_user
from tests.fakes.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.asyncio


async def test_lists_all_users_paginated() -> None:
    users = [make_user(username=f"usr{i}", email=f"u{i}@example.com") for i in range(5)]
    repo = InMemoryUserRepository(users)

    result = await ListUsers(repo).execute(UserFilters(), Page(limit=2, offset=0))

    assert result.total == 5
    assert len(result.items) == 2
    assert result.limit == 2
    assert result.offset == 0


async def test_filters_by_role() -> None:
    users = [
        make_user(username="admin1", email="a1@example.com", role=Role.ADMIN),
        make_user(username="user1", email="u1@example.com", role=Role.USER),
        make_user(username="user2", email="u2@example.com", role=Role.USER),
    ]
    repo = InMemoryUserRepository(users)

    result = await ListUsers(repo).execute(UserFilters(role=Role.USER), Page(limit=10, offset=0))

    assert result.total == 2
    assert all(u.role == Role.USER for u in result.items)


async def test_filters_by_active() -> None:
    users = [
        make_user(username="active1", email="a1@example.com", active=True),
        make_user(username="inactive1", email="i1@example.com", active=False),
    ]
    repo = InMemoryUserRepository(users)

    result = await ListUsers(repo).execute(UserFilters(active=False), Page(limit=10, offset=0))

    assert result.total == 1
    assert result.items[0].active is False
