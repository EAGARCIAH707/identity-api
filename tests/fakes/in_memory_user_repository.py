from __future__ import annotations

from uuid import UUID

from src.domain.entities.user import User
from src.domain.ports.user_repository import (
    Page,
    PaginatedUsers,
    UserFilters,
    UserRepository,
)


class InMemoryUserRepository(UserRepository):
    def __init__(self, users: list[User] | None = None) -> None:
        self._store: dict[UUID, User] = {u.id: u for u in (users or [])}

    async def add(self, user: User) -> User:
        self._store[user.id] = user
        return user

    async def get(self, user_id: UUID) -> User | None:
        return self._store.get(user_id)

    async def list(self, filters: UserFilters, page: Page) -> PaginatedUsers:
        items = list(self._store.values())
        if filters.role is not None:
            items = [u for u in items if u.role == filters.role]
        if filters.active is not None:
            items = [u for u in items if u.active == filters.active]
        items.sort(key=lambda u: u.created_at, reverse=True)
        sliced = items[page.offset : page.offset + page.limit]
        return PaginatedUsers(items=sliced, total=len(items), limit=page.limit, offset=page.offset)

    async def update(self, user: User) -> User:
        self._store[user.id] = user
        return user

    async def delete(self, user_id: UUID) -> bool:
        return self._store.pop(user_id, None) is not None

    async def find_by_username(self, username: str) -> User | None:
        for u in self._store.values():
            if u.username == username:
                return u
        return None

    async def find_by_email(self, email: str) -> User | None:
        normalized = email.strip().lower()
        for u in self._store.values():
            if u.email.lower() == normalized:
                return u
        return None
