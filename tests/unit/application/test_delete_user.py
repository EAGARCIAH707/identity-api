from __future__ import annotations

from uuid import uuid4

import pytest

from src.application.use_cases.delete_user import DeleteUser
from src.domain.exceptions import UserNotFound
from tests.builders import make_user
from tests.fakes.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.asyncio


async def test_deletes_existing_user() -> None:
    user = make_user()
    repo = InMemoryUserRepository([user])

    await DeleteUser(repo).execute(user.id)

    assert await repo.get(user.id) is None


async def test_raises_when_user_missing() -> None:
    repo = InMemoryUserRepository()
    with pytest.raises(UserNotFound):
        await DeleteUser(repo).execute(uuid4())
