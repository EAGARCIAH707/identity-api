from __future__ import annotations

from uuid import uuid4

import pytest

from src.application.dtos import UpdateUserCommand
from src.application.use_cases.update_user import UpdateUser
from src.domain.exceptions import (
    EmailAlreadyExists,
    UsernameAlreadyExists,
    UserNotFound,
)
from src.domain.value_objects.role import Role
from tests.builders import make_user
from tests.fakes.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.asyncio


async def test_updates_provided_fields_only() -> None:
    user = make_user()
    repo = InMemoryUserRepository([user])

    updated = await UpdateUser(repo).execute(
        user.id,
        UpdateUserCommand(first_name="Janet", role=Role.ADMIN),
    )

    assert updated.first_name == "Janet"
    assert updated.role == Role.ADMIN
    assert updated.username == user.username
    assert updated.email == user.email


async def test_raises_when_user_missing() -> None:
    repo = InMemoryUserRepository()

    with pytest.raises(UserNotFound):
        await UpdateUser(repo).execute(uuid4(), UpdateUserCommand(first_name="X"))


async def test_rejects_username_taken_by_another_user() -> None:
    a = make_user(username="alice", email="a@example.com")
    b = make_user(username="bob", email="b@example.com")
    repo = InMemoryUserRepository([a, b])

    with pytest.raises(UsernameAlreadyExists):
        await UpdateUser(repo).execute(b.id, UpdateUserCommand(username="alice"))


async def test_allows_keeping_same_username() -> None:
    a = make_user(username="alice", email="a@example.com")
    repo = InMemoryUserRepository([a])

    updated = await UpdateUser(repo).execute(
        a.id, UpdateUserCommand(username="alice", first_name="Alicia")
    )
    assert updated.first_name == "Alicia"


async def test_rejects_email_taken_by_another_user() -> None:
    a = make_user(username="alice", email="a@example.com")
    b = make_user(username="bob", email="b@example.com")
    repo = InMemoryUserRepository([a, b])

    with pytest.raises(EmailAlreadyExists):
        await UpdateUser(repo).execute(b.id, UpdateUserCommand(email="A@Example.com"))
