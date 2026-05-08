from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from src.domain.exceptions import InvalidUserData
from src.domain.value_objects.email import Email
from src.domain.value_objects.role import Role
from src.domain.value_objects.username import Username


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
        # Validate via value objects; their constructors raise InvalidEmail /
        # InvalidUsername (subclasses of InvalidUserData) on bad input. We
        # keep the storage as primitives so HTTP serialization stays trivial.
        Username(self.username)
        normalized_email = Email(self.email).value
        if self.email != normalized_email:
            object.__setattr__(self, "email", normalized_email)
        if not self.first_name:
            raise InvalidUserData("first_name is required", field="first_name")
        if not self.last_name:
            raise InvalidUserData("last_name is required", field="last_name")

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
            email=email.strip(),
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
            email=email.strip() if email is not None else self.email,
            first_name=first_name.strip() if first_name is not None else self.first_name,
            last_name=last_name.strip() if last_name is not None else self.last_name,
            role=role if role is not None else self.role,
            active=active if active is not None else self.active,
            updated_at=_utcnow(),
        )

    def activate(self) -> User:
        return self.with_updates(active=True)

    def deactivate(self) -> User:
        return self.with_updates(active=False)

    def promote_to(self, role: Role) -> User:
        return self.with_updates(role=role)
