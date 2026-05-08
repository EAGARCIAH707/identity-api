from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.error_handlers import register_exception_handlers
from src.api.middleware import RequestContextMiddleware, SecurityHeadersMiddleware
from src.api.v1.routers.health import router as health_router
from src.api.v1.routers.users import router as users_router
from src.infrastructure.auth.api_key import api_key_dependency
from src.infrastructure.config.settings import Settings, get_settings
from src.infrastructure.logging.setup import configure_logging
from src.infrastructure.persistence.sqlalchemy.session import Database

logger = logging.getLogger(__name__)

_ALLOWED_HEADERS = ["Authorization", "Content-Type", "X-API-Key", "X-Request-ID"]
_ALLOWED_METHODS = ["GET", "POST", "PATCH", "DELETE", "OPTIONS"]


def _run_migrations(database_url: str) -> None:
    """Apply Alembic migrations up to head. Idempotent."""
    from alembic.config import Config

    from alembic import command  # local import: alembic is heavy

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.auto_migrate_on_startup and settings.environment != "test":
            sync_url = settings.database_url.replace("+asyncpg", "+psycopg").replace(
                "+aiosqlite", ""
            )
            try:
                _run_migrations(sync_url)
                logger.info("migrations.applied")
            except Exception:
                logger.exception("migrations.failed")
                raise

        database = Database(settings)
        app.state.database = database
        app.state.settings = settings
        try:
            yield
        finally:
            await database.dispose()

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="REST API for user management (CRUD).",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=_ALLOWED_METHODS,
            allow_headers=_ALLOWED_HEADERS,
        )

    app.add_middleware(
        SecurityHeadersMiddleware,
        enable_hsts=settings.environment not in {"local", "test"},
    )
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    auth = api_key_dependency(settings)

    app.include_router(health_router)
    app.include_router(users_router, prefix="/api/v1", dependencies=[Depends(auth)])

    return app


app = create_app()
