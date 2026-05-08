from __future__ import annotations

from dataclasses import dataclass

from src.domain.value_objects.role import Role


@dataclass(frozen=True, slots=True)
class CreateUserCommand:
    username: str
    email: str
    first_name: str
    last_name: str
    role: Role = Role.USER
    active: bool = True


@dataclass(frozen=True, slots=True)
class UpdateUserCommand:
    username: str | None = None
    email: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    role: Role | None = None
    active: bool | None = None
