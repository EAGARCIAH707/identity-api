from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from contextvars import ContextVar

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("api.access")

_request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


def get_request_id() -> str | None:
    """Return the current request id, if set by RequestContextMiddleware."""
    return _request_id_var.get()


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Adds a request id and access log line for every request.

    The request id is exposed via a contextvar so any logger emitting during
    the request lifecycle can correlate logs end-to-end.
    """

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        # Persist on request.state so exception handlers (which run AFTER the
        # contextvar has been reset in `finally`) can still read it.
        request.state.request_id = request_id
        token = _request_id_var.set(request_id)
        start = time.perf_counter()
        try:
            try:
                response: Response = await call_next(request)
            except Exception:
                elapsed_ms = (time.perf_counter() - start) * 1000
                logger.exception(
                    "request.failed",
                    extra={
                        "request_id": request_id,
                        "method": request.method,
                        "path": request.url.path,
                        "elapsed_ms": round(elapsed_ms, 2),
                    },
                )
                raise

            elapsed_ms = (time.perf_counter() - start) * 1000
            response.headers["X-Request-ID"] = request_id
            logger.info(
                "request.completed",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "elapsed_ms": round(elapsed_ms, 2),
                },
            )
            return response
        finally:
            _request_id_var.reset(token)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Set conservative security response headers on every response.

    HSTS is only emitted outside of local/test environments — locally we
    serve plain HTTP and forcing HSTS pollutes browser state.
    """

    def __init__(self, app: object, *, enable_hsts: bool = False) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self._enable_hsts = enable_hsts

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if self._enable_hsts:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response
