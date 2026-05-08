from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entities.user import User
from src.domain.ports.user_repository import (
    Page,
    PaginatedUsers,
    UserFilters,
    UserRepository,
)
from src.infrastructure.persistence.sqlalchemy.mappers import (
    to_domain,
    to_model,
    update_model,
)
from src.infrastructure.persistence.sqlalchemy.models import UserModel


class SqlAlchemyUserRepository(UserRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, user: User) -> User:
        model = to_model(user)
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return to_domain(model)

    async def get(self, user_id: UUID) -> User | None:
        model = await self._session.get(UserModel, user_id)
        return to_domain(model) if model else None

    async def list(self, filters: UserFilters, page: Page) -> PaginatedUsers:
        stmt = select(UserModel)
        count_stmt = select(func.count()).select_from(UserModel)

        if filters.role is not None:
            stmt = stmt.where(UserModel.role == filters.role.value)
            count_stmt = count_stmt.where(UserModel.role == filters.role.value)
        if filters.active is not None:
            stmt = stmt.where(UserModel.active == filters.active)
            count_stmt = count_stmt.where(UserModel.active == filters.active)

        stmt = stmt.order_by(UserModel.created_at.desc()).limit(page.limit).offset(page.offset)

        result = await self._session.execute(stmt)
        items = [to_domain(m) for m in result.scalars().all()]
        total = (await self._session.execute(count_stmt)).scalar_one()

        return PaginatedUsers(items=items, total=total, limit=page.limit, offset=page.offset)

    async def update(self, user: User) -> User:
        model = await self._session.get(UserModel, user.id)
        if model is None:
            raise RuntimeError(f"UserModel {user.id} disappeared during update")
        update_model(model, user)
        await self._session.flush()
        await self._session.refresh(model)
        return to_domain(model)

    async def delete(self, user_id: UUID) -> bool:
        result = await self._session.execute(delete(UserModel).where(UserModel.id == user_id))
        return (result.rowcount or 0) > 0

    async def exists_by_username(self, username: str, exclude_id: UUID | None = None) -> bool:
        stmt = select(UserModel.id).where(UserModel.username == username)
        if exclude_id is not None:
            stmt = stmt.where(UserModel.id != exclude_id)
        return (await self._session.execute(stmt)).first() is not None

    async def exists_by_email(self, email: str, exclude_id: UUID | None = None) -> bool:
        normalized = email.strip().lower()
        stmt = select(UserModel.id).where(UserModel.email == normalized)
        if exclude_id is not None:
            stmt = stmt.where(UserModel.id != exclude_id)
        return (await self._session.execute(stmt)).first() is not None
