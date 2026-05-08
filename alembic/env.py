from __future__ import annotations

import os
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context

# Make `src.*` importable when alembic runs from a CLI.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.infrastructure.persistence.sqlalchemy.base import Base  # noqa: E402
from src.infrastructure.persistence.sqlalchemy import models  # noqa: E402,F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


def _resolve_database_url() -> str:
    """Return a sync SQLAlchemy URL for Alembic to use."""
    url = os.getenv("DATABASE_URL") or config.get_main_option("sqlalchemy.url") or ""
    # Force sync drivers so alembic can run regardless of how the app declares
    # the URL (asyncpg / aiosqlite are async-only).
    url = url.replace("+asyncpg", "+psycopg").replace("+aiosqlite", "")
    return url


config.set_main_option("sqlalchemy.url", _resolve_database_url())

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


# Deterministic int64 id for the migration advisory lock. Picked once and
# pinned: any value works as long as every replica uses the same one. We use
# the integer part of e * 1e9 ("user-management" mnemonic) — keeps it
# distinct from other apps that might share the same Postgres cluster.
_MIGRATION_ADVISORY_LOCK_ID = 2718281828


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        # Serialize concurrent migrations across replicas (Cloud Run / Dokploy
        # can boot multiple pods that all run `alembic upgrade head` on
        # startup). Postgres advisory locks are session-scoped and
        # automatically released on disconnect, so they're safe even if the
        # pod crashes mid-migration. SQLite has a single writer by design,
        # so the lock is unnecessary there.
        #
        # We must take the lock in AUTOCOMMIT mode: a regular `SELECT
        # pg_advisory_lock(...)` opens an implicit transaction that swallows
        # the migration's own transaction (or pushes it into a savepoint),
        # leaving DDL changes uncommitted when the connection closes.
        dialect = connection.dialect.name
        autocommit_conn = (
            connection.execution_options(isolation_level="AUTOCOMMIT")
            if dialect == "postgresql"
            else connection
        )
        if dialect == "postgresql":
            autocommit_conn.exec_driver_sql(
                f"SELECT pg_advisory_lock({_MIGRATION_ADVISORY_LOCK_ID})"
            )
        try:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
                compare_server_default=True,
            )

            with context.begin_transaction():
                context.run_migrations()
        finally:
            if dialect == "postgresql":
                autocommit_conn.exec_driver_sql(
                    f"SELECT pg_advisory_unlock({_MIGRATION_ADVISORY_LOCK_ID})"
                )


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
