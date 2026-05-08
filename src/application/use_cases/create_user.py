from __future__ import annotations

from src.application.dtos import CreateUserCommand
from src.domain.entities.user import User
from src.domain.exceptions import EmailAlreadyExists, UsernameAlreadyExists
from src.domain.ports.user_repository import UserRepository


class CreateUser:
    def __init__(self, repository: UserRepository) -> None:
        self._repository = repository

    async def execute(self, command: CreateUserCommand) -> User:
        if await self._repository.exists_by_username(command.username):
            raise UsernameAlreadyExists(command.username)
        if await self._repository.exists_by_email(command.email):
            raise EmailAlreadyExists(command.email)

        user = User.create(
            username=command.username,
            email=command.email,
            first_name=command.first_name,
            last_name=command.last_name,
            role=command.role,
            active=command.active,
        )
        return await self._repository.add(user)
