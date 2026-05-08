from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from src.domain.exceptions import InvalidUserData
from src.domain.value_objects.role import Role


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(slots=True)
class User:
    id: UUID
    username: str
    email: str
    first_name: str
    last_name: str
    role: Role
    active: bool
    created_at: datetime
    updated_at: datetime

    def __post_init__(self) -> None:
        self._validate()

    @classmethod
    def create(
        cls,
        *,
        username: str,
        email: str,
        first_name: str,
        last_name: str,
        role: Role = Role.USER,
        active: bool = True,
    ) -> User:
        now = _utcnow()
        return cls(
            id=uuid4(),
            username=username.strip(),
            email=email.strip().lower(),
            first_name=first_name.strip(),
            last_name=last_name.strip(),
            role=role,
            active=active,
            created_at=now,
            updated_at=now,
        )

    def with_updates(
        self,
        *,
        username: str | None = None,
        email: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
        role: Role | None = None,
        active: bool | None = None,
    ) -> User:
        return replace(
            self,
            username=username.strip() if username is not None else self.username,
            email=email.strip().lower() if email is not None else self.email,
            first_name=first_name.strip() if first_name is not None else self.first_name,
            last_name=last_name.strip() if last_name is not None else self.last_name,
            role=role if role is not None else self.role,
            active=active if active is not None else self.active,
            updated_at=_utcnow(),
        )

    def _validate(self) -> None:
        if not self.username or len(self.username) < 3:
            raise InvalidUserData("username must be at least 3 characters")
        if len(self.username) > 50:
            raise InvalidUserData("username must be at most 50 characters")
        local, _, domain = self.email.partition("@")
        if not local or not domain or "." not in domain:
            raise InvalidUserData("email is not a valid address")
        if not self.first_name:
            raise InvalidUserData("first_name is required")
        if not self.last_name:
            raise InvalidUserData("last_name is required")
