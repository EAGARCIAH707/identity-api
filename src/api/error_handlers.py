from __future__ import annotations

import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from src.domain.exceptions import (
    DomainError,
    EmailAlreadyExists,
    InvalidUserData,
    UsernameAlreadyExists,
    UserNotFound,
)

logger = logging.getLogger(__name__)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(UserNotFound)
    async def _handle_not_found(_: Request, exc: UserNotFound) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": str(exc), "code": "user_not_found"},
        )

    @app.exception_handler(UsernameAlreadyExists)
    async def _handle_username_conflict(_: Request, exc: UsernameAlreadyExists) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc), "code": "username_already_exists"},
        )

    @app.exception_handler(EmailAlreadyExists)
    async def _handle_email_conflict(_: Request, exc: EmailAlreadyExists) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc), "code": "email_already_exists"},
        )

    @app.exception_handler(InvalidUserData)
    async def _handle_invalid_data(_: Request, exc: InvalidUserData) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": str(exc), "code": "invalid_user_data"},
        )

    @app.exception_handler(DomainError)
    async def _handle_domain_error(_: Request, exc: DomainError) -> JSONResponse:
        logger.warning("unmapped domain error: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": str(exc), "code": "domain_error"},
        )
