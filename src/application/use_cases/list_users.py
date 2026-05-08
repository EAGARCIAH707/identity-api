from __future__ import annotations

from src.domain.ports.user_repository import (
    Page,
    PaginatedUsers,
    UserFilters,
    UserRepository,
)


class ListUsers:
    def __init__(self, repository: UserRepository) -> None:
        self._repository = repository

    async def execute(self, filters: UserFilters, page: Page) -> PaginatedUsers:
        return await self._repository.list(filters, page)
