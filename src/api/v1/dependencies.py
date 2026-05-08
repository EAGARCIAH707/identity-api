from __future__ import annotations

from collections.abc import AsyncIterator
from typing import cast

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.use_cases.create_user import CreateUser
from src.application.use_cases.delete_user import DeleteUser
from src.application.use_cases.get_user import GetUser
from src.application.use_cases.list_users import ListUsers
from src.application.use_cases.update_user import UpdateUser
from src.domain.ports.user_repository import UserRepository
from src.infrastructure.persistence.sqlalchemy.session import Database
from src.infrastructure.persistence.sqlalchemy.user_repository import (
    SqlAlchemyUserRepository,
)


def get_database(request: Request) -> Database:
    return cast(Database, request.app.state.database)


async def get_session(database: Database = Depends(get_database)) -> AsyncIterator[AsyncSession]:
    async with database.session() as session:
        yield session


def get_user_repository(
    session: AsyncSession = Depends(get_session),
) -> UserRepository:
    return SqlAlchemyUserRepository(session)


def get_create_user(repo: UserRepository = Depends(get_user_repository)) -> CreateUser:
    return CreateUser(repo)


def get_get_user(repo: UserRepository = Depends(get_user_repository)) -> GetUser:
    return GetUser(repo)


def get_list_users(repo: UserRepository = Depends(get_user_repository)) -> ListUsers:
    return ListUsers(repo)


def get_update_user(repo: UserRepository = Depends(get_user_repository)) -> UpdateUser:
    return UpdateUser(repo)


def get_delete_user(repo: UserRepository = Depends(get_user_repository)) -> DeleteUser:
    return DeleteUser(repo)
