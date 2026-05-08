from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from uuid import UUID

from src.domain.entities.user import User
from src.domain.value_objects.role import Role


@dataclass(frozen=True, slots=True)
class UserFilters:
    """Domain-level filtering criteria for listing users."""

    role: Role | None = None
    active: bool | None = None


@dataclass(frozen=True, slots=True)
class Page:
    """Domain-level slicing primitive (limit/offset).

    Lives in the port file because both filters and slicing are inputs the
    repository needs; they are *not* HTTP-coupled — adapters translate
    HTTP query params into these dataclasses.
    """

    limit: int = 50
    offset: int = 0


@dataclass(frozen=True, slots=True)
class PaginatedUsers:
    items: list[User]
    total: int
    limit: int
    offset: int


class UserRepository(ABC):
    """Port: persistence boundary for the User aggregate.

    Cohesive CRUD + targeted lookups. Adapters are responsible for
    translating storage-level integrity violations (e.g. unique-constraint
    races) into the corresponding domain exceptions.
    """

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
    async def find_by_username(self, username: str) -> User | None: ...

    @abstractmethod
    async def find_by_email(self, email: str) -> User | None: ...
