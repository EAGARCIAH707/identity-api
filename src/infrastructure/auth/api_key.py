from __future__ import annotations

import hmac
from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

from src.infrastructure.config.settings import Settings, get_settings


def _scheme(settings: Settings) -> APIKeyHeader:
    return APIKeyHeader(name=settings.api_key_header, auto_error=False)


def api_key_dependency(
    settings: Settings | None = None,
) -> Callable[[str | None], Awaitable[None]]:
    settings = settings or get_settings()
    header_scheme = _scheme(settings)

    async def _verify(provided: str | None = Security(header_scheme)) -> None:
        if not provided or not hmac.compare_digest(provided, settings.api_key):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing API key",
                headers={"WWW-Authenticate": 'ApiKey realm="user-management"'},
            )

    return _verify
