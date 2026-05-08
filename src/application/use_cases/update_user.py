from __future__ import annotations

from uuid import UUID

from src.application.dtos import UpdateUserCommand
from src.domain.entities.user import User
from src.domain.exceptions import (
    EmailAlreadyExists,
    UsernameAlreadyExists,
    UserNotFound,
)
from src.domain.ports.user_repository import UserRepository


class UpdateUser:
    def __init__(self, repository: UserRepository) -> None:
        self._repository = repository

    async def execute(self, user_id: UUID, command: UpdateUserCommand) -> User:
        existing = await self._repository.get(user_id)
        if existing is None:
            raise UserNotFound(user_id)

        # Best-effort pre-checks; the adapter must still translate
        # IntegrityError on update() to honour these invariants under
        # concurrent writes.
        if command.username is not None and command.username != existing.username:
            collision = await self._repository.find_by_username(command.username)
            if collision is not None and collision.id != user_id:
                raise UsernameAlreadyExists(command.username)

        if command.email is not None and command.email.strip().lower() != existing.email.lower():
            collision = await self._repository.find_by_email(command.email)
            if collision is not None and collision.id != user_id:
                raise EmailAlreadyExists(command.email)

        updated = existing.with_updates(
            username=command.username,
            email=command.email,
            first_name=command.first_name,
            last_name=command.last_name,
            role=command.role,
            active=command.active,
        )
        return await self._repository.update(updated)
