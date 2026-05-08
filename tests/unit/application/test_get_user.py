from __future__ import annotations

from uuid import uuid4

import pytest

from src.application.use_cases.get_user import GetUser
from src.domain.exceptions import UserNotFound
from tests.builders import make_user
from tests.fakes.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.asyncio


async def test_returns_user_when_present() -> None:
    user = make_user()
    repo = InMemoryUserRepository([user])
    use_case = GetUser(repo)

    found = await use_case.execute(user.id)

    assert found == user


async def test_raises_when_missing() -> None:
    use_case = GetUser(InMemoryUserRepository())

    with pytest.raises(UserNotFound):
        await use_case.execute(uuid4())
