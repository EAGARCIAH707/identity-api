from __future__ import annotations

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from src.api.v1.dependencies import (
    get_create_user,
    get_delete_user,
    get_get_user,
    get_list_users,
    get_update_user,
)
from src.api.v1.schemas.user import (
    ErrorResponse,
    UserCreate,
    UserList,
    UserRead,
    UserUpdate,
)
from src.application.dtos import CreateUserCommand, UpdateUserCommand
from src.application.use_cases.create_user import CreateUser
from src.application.use_cases.delete_user import DeleteUser
from src.application.use_cases.get_user import GetUser
from src.application.use_cases.list_users import ListUsers
from src.application.use_cases.update_user import UpdateUser
from src.domain.ports.user_repository import Page, UserFilters
from src.domain.value_objects.role import Role

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/users", tags=["users"])


COMMON_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing or invalid API key"},
    422: {"model": ErrorResponse, "description": "Validation error"},
}


@router.post(
    "",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        **COMMON_RESPONSES,
        409: {"model": ErrorResponse, "description": "Username or email already exists"},
    },
    summary="Create a new user",
)
async def create_user(
    payload: UserCreate,
    use_case: Annotated[CreateUser, Depends(get_create_user)],
) -> UserRead:
    user = await use_case.execute(
        CreateUserCommand(
            username=payload.username,
            email=payload.email,
            first_name=payload.first_name,
            last_name=payload.last_name,
            role=payload.role,
            active=payload.active,
        )
    )
    logger.info("user.created", extra={"user_id": str(user.id)})
    return UserRead.from_entity(user)


@router.get(
    "",
    response_model=UserList,
    responses=COMMON_RESPONSES,
    summary="List users (paginated)",
)
async def list_users(
    use_case: Annotated[ListUsers, Depends(get_list_users)],
    role: Role | None = Query(default=None, description="Filter by role"),
    active: bool | None = Query(default=None, description="Filter by active status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> UserList:
    result = await use_case.execute(
        UserFilters(role=role, active=active),
        Page(limit=limit, offset=offset),
    )
    return UserList(
        items=[UserRead.from_entity(u) for u in result.items],
        total=result.total,
        limit=result.limit,
        offset=result.offset,
    )


@router.get(
    "/{user_id}",
    response_model=UserRead,
    responses={
        **COMMON_RESPONSES,
        404: {"model": ErrorResponse, "description": "User not found"},
    },
    summary="Retrieve a user by id",
)
async def get_user(
    user_id: UUID,
    use_case: Annotated[GetUser, Depends(get_get_user)],
) -> UserRead:
    user = await use_case.execute(user_id)
    return UserRead.from_entity(user)


@router.patch(
    "/{user_id}",
    response_model=UserRead,
    responses={
        **COMMON_RESPONSES,
        404: {"model": ErrorResponse, "description": "User not found"},
        409: {"model": ErrorResponse, "description": "Username or email already exists"},
    },
    summary="Partial update of a user",
)
async def update_user(
    user_id: UUID,
    payload: UserUpdate,
    use_case: Annotated[UpdateUser, Depends(get_update_user)],
) -> UserRead:
    user = await use_case.execute(
        user_id,
        UpdateUserCommand(
            username=payload.username,
            email=payload.email,
            first_name=payload.first_name,
            last_name=payload.last_name,
            role=payload.role,
            active=payload.active,
        ),
    )
    logger.info("user.updated", extra={"user_id": str(user.id)})
    return UserRead.from_entity(user)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **COMMON_RESPONSES,
        404: {"model": ErrorResponse, "description": "User not found"},
    },
    summary="Delete a user",
)
async def delete_user(
    user_id: UUID,
    use_case: Annotated[DeleteUser, Depends(get_delete_user)],
) -> Response:
    await use_case.execute(user_id)
    logger.info("user.deleted", extra={"user_id": str(user_id)})
    return Response(status_code=status.HTTP_204_NO_CONTENT)
