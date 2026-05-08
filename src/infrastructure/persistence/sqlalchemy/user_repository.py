from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entities.user import User
from src.domain.exceptions import (
    EmailAlreadyExists,
    UsernameAlreadyExists,
    UserNotFound,
)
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


def _translate_integrity(exc: IntegrityError, user: User) -> Exception:
    """Translate a DB unique-violation into the matching domain exception.

    Both Postgres ("duplicate key value violates unique constraint
    'uq_users_username'") and SQLite ("UNIQUE constraint failed:
    users.username") mention the offending column name in the message,
    so a case-insensitive substring match is sufficient.
    """
    msg = str(exc.orig).lower() if exc.orig is not None else str(exc).lower()
    username_idx = msg.find("username")
    email_idx = msg.find("email")

    if username_idx != -1 and (email_idx == -1 or username_idx < email_idx):
        return UsernameAlreadyExists(user.username)
    if email_idx != -1:
        return EmailAlreadyExists(user.email)
    return exc


class SqlAlchemyUserRepository(UserRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, user: User) -> User:
        model = to_model(user)
        self._session.add(model)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            translated = _translate_integrity(exc, user)
            if translated is exc:
                raise
            raise translated from exc
        await self._session.refresh(model)
        return to_domain(model)

    async def get(self, user_id: UUID) -> User | None:
        model = await self._session.get(UserModel, user_id)
        return to_domain(model) if model else None

    async def list(self, filters: UserFilters, page: Page) -> PaginatedUsers:
        stmt = select(UserModel, func.count().over().label("total"))

        if filters.role is not None:
            stmt = stmt.where(UserModel.role == filters.role.value)
        if filters.active is not None:
            stmt = stmt.where(UserModel.active == filters.active)

        stmt = (
            stmt.order_by(UserModel.created_at.desc(), UserModel.id.desc())
            .limit(page.limit)
            .offset(page.offset)
        )

        result = (await self._session.execute(stmt)).all()
        items = [to_domain(row[0]) for row in result]
        total = int(result[0][1]) if result else 0

        return PaginatedUsers(items=items, total=total, limit=page.limit, offset=page.offset)

    async def update(self, user: User) -> User:
        model = await self._session.get(UserModel, user.id)
        if model is None:
            raise UserNotFound(user.id)
        update_model(model, user)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            translated = _translate_integrity(exc, user)
            if translated is exc:
                raise
            raise translated from exc
        await self._session.refresh(model)
        return to_domain(model)

    async def delete(self, user_id: UUID) -> bool:
        result = cast(
            CursorResult[Any],
            await self._session.execute(delete(UserModel).where(UserModel.id == user_id)),
        )
        return (result.rowcount or 0) > 0

    async def find_by_username(self, username: str) -> User | None:
        stmt = select(UserModel).where(UserModel.username == username)
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return to_domain(model) if model else None

    async def find_by_email(self, email: str) -> User | None:
        normalized = email.strip().lower()
        stmt = select(UserModel).where(UserModel.email == normalized)
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return to_domain(model) if model else None
