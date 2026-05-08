from __future__ import annotations

from uuid import UUID

from src.domain.exceptions import UserNotFound
from src.domain.ports.user_repository import UserRepository


class DeleteUser:
    def __init__(self, repository: UserRepository) -> None:
        self._repository = repository

    async def execute(self, user_id: UUID) -> None:
        deleted = await self._repository.delete(user_id)
        if not deleted:
            raise UserNotFound(user_id)
