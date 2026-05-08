from __future__ import annotations

import pytest

from src.application.use_cases.create_user import CreateUser
from src.domain.exceptions import EmailAlreadyExists, UsernameAlreadyExists
from src.domain.value_objects.role import Role
from tests.builders import make_create_command, make_user
from tests.fakes.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.asyncio


async def test_creates_user_with_valid_data() -> None:
    repo = InMemoryUserRepository()
    use_case = CreateUser(repo)

    user = await use_case.execute(make_create_command(role=Role.ADMIN))

    assert user.id is not None
    assert user.username == "jdoe"
    assert user.role == Role.ADMIN
    stored = await repo.get(user.id)
    assert stored == user


async def test_rejects_duplicate_username() -> None:
    existing = make_user(username="jdoe", email="other@example.com")
    repo = InMemoryUserRepository([existing])
    use_case = CreateUser(repo)

    with pytest.raises(UsernameAlreadyExists):
        await use_case.execute(make_create_command(username="jdoe"))


async def test_rejects_duplicate_email_case_insensitive() -> None:
    existing = make_user(username="other", email="jane@example.com")
    repo = InMemoryUserRepository([existing])
    use_case = CreateUser(repo)

    with pytest.raises(EmailAlreadyExists):
        await use_case.execute(make_create_command(username="newone", email="JANE@example.com"))
