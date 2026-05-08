from __future__ import annotations

from src.application.dtos import CreateUserCommand
from src.domain.entities.user import User
from src.domain.value_objects.role import Role


def make_create_command(
    *,
    username: str = "jdoe",
    email: str = "jane@example.com",
    first_name: str = "Jane",
    last_name: str = "Doe",
    role: Role = Role.USER,
    active: bool = True,
) -> CreateUserCommand:
    return CreateUserCommand(
        username=username,
        email=email,
        first_name=first_name,
        last_name=last_name,
        role=role,
        active=active,
    )


def make_user(**overrides: object) -> User:
    base: dict[str, object] = {
        "username": "jdoe",
        "email": "jane@example.com",
        "first_name": "Jane",
        "last_name": "Doe",
        "role": Role.USER,
        "active": True,
    }
    base.update(overrides)
    return User.create(**base)  # type: ignore[arg-type]
