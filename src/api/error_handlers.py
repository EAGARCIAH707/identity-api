from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from src.api.middleware import get_request_id
from src.domain.exceptions import (
    EmailAlreadyExists,
    InvalidUserData,
    UsernameAlreadyExists,
    UserNotFound,
)

logger = logging.getLogger(__name__)


def register_exception_handlers(app: FastAPI) -> None:
    """Register exception → HTTP mapping handlers.

    Design choice: only *known* domain exceptions are mapped to specific
    statuses. Unknown ``DomainError`` subclasses intentionally fall through
    to the generic ``Exception`` handler (500). Mapping every unmapped domain
    error to 422 was hiding real semantic mismatches (e.g. an account-locked
    error is not "validation failed"); a loud 500 forces the right mapping.
    """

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
        body: dict[str, Any] = {"detail": str(exc), "code": "invalid_user_data"}
        field = getattr(exc, "field", None)
        if field:
            body["field"] = field
            body["value"] = getattr(exc, "value", None)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=body,
        )

    @app.exception_handler(IntegrityError)
    async def _handle_integrity_error(_: Request, exc: IntegrityError) -> JSONResponse:
        # Don't leak DB driver details (constraint names, SQL fragments).
        logger.warning("integrity.violation type=%s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "detail": "Resource conflict — uniqueness or referential integrity violated",
                "code": "integrity_violation",
            },
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        # Log only the type to avoid leaking PII embedded in the message.
        logger.exception("unhandled.exception type=%s", type(exc).__name__)
        body: dict[str, Any] = {
            "code": "internal_error",
            "detail": "Internal server error",
        }
        rid = getattr(request.state, "request_id", None) or get_request_id()
        if rid:
            body["request_id"] = rid
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=body,
        )
