from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from uuid import UUID

from src.domain.entities.user import User
from src.domain.value_objects.role import Role


@dataclass(frozen=True, slots=True)
class UserFilters:
    role: Role | None = None
    active: bool | None = None


@dataclass(frozen=True, slots=True)
class Page:
    limit: int = 50
    offset: int = 0


@dataclass(frozen=True, slots=True)
class PaginatedUsers:
    items: list[User]
    total: int
    limit: int
    offset: int


class UserRepository(ABC):
    """Port: persistence boundary for the User aggregate."""

    @abstractmethod
    async def add(self, user: User) -> User: ...

    @abstractmethod
    async def get(self, user_id: UUID) -> User | None: ...

    @abstractmethod
    async def list(self, filters: UserFilters, page: Page) -> PaginatedUsers: ...

    @abstractmethod
    async def update(self, user: User) -> User: ...

    @abstractmethod
    async def delete(self, user_id: UUID) -> bool: ...

    @abstractmethod
    async def exists_by_username(self, username: str, exclude_id: UUID | None = None) -> bool: ...

    @abstractmethod
    async def exists_by_email(self, email: str, exclude_id: UUID | None = None) -> bool: ...
