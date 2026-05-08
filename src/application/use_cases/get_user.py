from __future__ import annotations

from uuid import UUID

from src.domain.entities.user import User
from src.domain.exceptions import UserNotFound
from src.domain.ports.user_repository import UserRepository


class GetUser:
    def __init__(self, repository: UserRepository) -> None:
        self._repository = repository

    async def execute(self, user_id: UUID) -> User:
        user = await self._repository.get(user_id)
        if user is None:
            raise UserNotFound(user_id)
        return user
