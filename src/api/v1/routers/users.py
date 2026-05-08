from __future__ import annotations

import logging
from typing import Annotated, Any
from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status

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


COMMON_RESPONSES: dict[int | str, dict[str, Any]] = {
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


def _build_link_header(
    request: Request,
    *,
    total: int,
    limit: int,
    offset: int,
    extra_params: dict[str, str],
) -> str:
    """Build an RFC 8288 Link header for pagination."""
    base_url = str(request.url.remove_query_params(["limit", "offset"]))
    sep = "&" if "?" in base_url else "?"

    def _link(target_offset: int, rel: str) -> str:
        params = {**extra_params, "limit": str(limit), "offset": str(target_offset)}
        return f'<{base_url}{sep}{urlencode(params)}>; rel="{rel}"'

    parts: list[str] = []
    parts.append(_link(0, "first"))

    last_offset = max(((total - 1) // limit) * limit, 0) if total > 0 else 0
    parts.append(_link(last_offset, "last"))

    if offset + limit < total:
        parts.append(_link(offset + limit, "next"))
    if offset > 0:
        prev_offset = max(offset - limit, 0)
        parts.append(_link(prev_offset, "prev"))

    return ", ".join(parts)


@router.get(
    "",
    response_model=UserList,
    responses=COMMON_RESPONSES,
    summary="List users (paginated)",
)
async def list_users(
    request: Request,
    response: Response,
    use_case: Annotated[ListUsers, Depends(get_list_users)],
    role: Role | None = Query(default=None, description="Filter by role"),
    active: bool | None = Query(default=None, description="Filter by active status"),
    limit: int = Query(
        default=50,
        ge=1,
        le=200,
        description="Maximum number of items to return per page (1-200).",
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Number of items to skip from the beginning of the result set.",
    ),
) -> UserList:
    result = await use_case.execute(
        UserFilters(role=role, active=active),
        Page(limit=limit, offset=offset),
    )
    extra_params: dict[str, str] = {}
    if role is not None:
        extra_params["role"] = role.value
    if active is not None:
        extra_params["active"] = "true" if active else "false"

    response.headers["X-Total-Count"] = str(result.total)
    response.headers["Link"] = _build_link_header(
        request,
        total=result.total,
        limit=result.limit,
        offset=result.offset,
        extra_params=extra_params,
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
    """Delete a user by id.

    Returns 404 when the user does not exist. Some teams prefer a strictly
    idempotent 204-always; we deliberately return 404 so observability tools
    can distinguish "deleted now" from "already gone" — useful for auditing
    and detecting client-side bugs that retry blindly.
    """
    await use_case.execute(user_id)
    logger.info("user.deleted", extra={"user_id": str(user_id)})
    return Response(status_code=status.HTTP_204_NO_CONTENT)
