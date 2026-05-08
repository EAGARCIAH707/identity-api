from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text

from src.api.v1.dependencies import get_database
from src.infrastructure.persistence.sqlalchemy.session import Database

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness probe")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", summary="Readiness probe (checks DB)")
async def ready(database: Database = Depends(get_database)) -> dict[str, str]:
    # Pure connectivity probe: open a connection, run SELECT 1, close.
    # We deliberately do NOT verify alembic head — schema-version checks are
    # too expensive for a readiness probe (called every few seconds by the
    # orchestrator) and a stale-schema replica is a deploy concern, not a
    # readiness concern.
    try:
        async with database.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="database unavailable",
        ) from exc
    return {"status": "ready"}
