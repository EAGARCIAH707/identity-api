"""Top-level test fixtures.

Design choice: the test suite runs against a real Postgres provisioned via
``testcontainers`` — never SQLite. Production is Postgres (asyncpg + MVCC +
native UUID + ``DateTime(timezone=True)``); SQLite-in-memory diverges on all
of those, so any "tests pass on SQLite" claim is a lie when the production
driver is asyncpg. The trade-off is a one-time ~5s container boot per test
session; we judge that worth paying for honest E2E coverage.

Fixture topology:
    pg_container (session)        — single Postgres container per session
        └── pg_url (session)
            └── _migrated_pg_url (session) — runs `alembic upgrade head` ONCE
                └── settings (function)
                    └── database (function) — TRUNCATEs between tests
                        └── client (function)

Pure-unit tests under ``tests/unit/`` use ``InMemoryUserRepository`` and
never touch the container, so they remain Docker-independent.

Markers:
    @pytest.mark.integration — applied in ``tests/integration/`` only. The
    ``--run-integration`` / ``RUN_INTEGRATION=1`` gate skips them by default
    so a contributor without Docker can still run unit + api locally (api
    will skip via ``pg_container`` if Docker is missing, gracefully).
"""

from __future__ import annotations

import os
import socket
import time
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from src.api.app import create_app
from src.infrastructure.config.settings import Settings
from src.infrastructure.persistence.sqlalchemy.session import Database

try:
    from testcontainers.postgres import PostgresContainer
except Exception:  # pragma: no cover — testcontainers optional
    PostgresContainer = None  # type: ignore[misc, assignment]

TEST_API_KEY = "test-api-key-12345"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--run-integration",
        action="store_true",
        default=False,
        help="run integration-marked tests (deeper repository checks)",
    )


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    run_integration = config.getoption("--run-integration") or os.environ.get(
        "RUN_INTEGRATION"
    ) in {"1", "true", "yes"}
    if run_integration:
        return
    skip_marker = pytest.mark.skip(
        reason="integration tests require --run-integration or RUN_INTEGRATION=1"
    )
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip_marker)


def _wait_for_postgres(container: object, timeout: float = 30.0) -> None:
    host = container.get_container_host_ip()  # type: ignore[attr-defined]
    port = int(container.get_exposed_port(5432))  # type: ignore[attr-defined]
    deadline = time.time() + timeout
    last_err: Exception | None = None
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=2):
                # Socket open is necessary but not sufficient — Postgres
                # listens before it accepts auth. Sleep a beat.
                time.sleep(0.5)
                return
        except OSError as exc:
            last_err = exc
            time.sleep(0.5)
    raise RuntimeError(
        f"Postgres testcontainer did not become reachable on {host}:{port}: {last_err}"
    )


@pytest.fixture(scope="session")
def pg_container() -> Iterator[object]:
    if PostgresContainer is None:
        pytest.skip("testcontainers not installed")
    try:
        container = PostgresContainer("postgres:17-alpine")
        container.start()
    except Exception as exc:  # pragma: no cover — Docker absent / unhealthy
        pytest.skip(f"Docker not available for testcontainers: {exc}")
    _wait_for_postgres(container)
    try:
        yield container
    finally:
        container.stop()


@pytest.fixture(scope="session")
def pg_url(pg_container: object) -> str:
    raw = pg_container.get_connection_url()  # type: ignore[attr-defined]
    for prefix in ("postgresql+psycopg2://", "postgresql+psycopg://", "postgresql://"):
        if raw.startswith(prefix):
            return "postgresql+asyncpg://" + raw[len(prefix) :]
    return raw


@pytest.fixture(scope="session")
def _migrated_pg_url(pg_url: str) -> str:
    """Materialize the schema once per session via ``alembic upgrade head``.

    Runs the same migration scripts production runs, against the shared
    testcontainer. Tests truncate between runs; we don't drop+recreate per
    test because that costs roughly an order of magnitude more for a
    one-table schema.
    """
    from alembic.config import Config

    from alembic import command

    sync_url = pg_url.replace("+asyncpg", "+psycopg")
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", sync_url)
    command.upgrade(cfg, "head")
    return pg_url


@pytest.fixture
def settings(_migrated_pg_url: str) -> Settings:
    return Settings(
        environment="test",
        database_url=_migrated_pg_url,
        api_key=TEST_API_KEY,
        auto_migrate_on_startup=False,
        log_level="WARNING",
    )


@pytest_asyncio.fixture
async def database(settings: Settings) -> AsyncIterator[Database]:
    """Per-test database handle. Truncates ``users`` (CASCADE) before yielding
    so each test starts from a clean slate without re-running migrations."""
    db = Database(settings)
    async with db.engine.begin() as conn:
        await conn.execute(text("TRUNCATE TABLE users RESTART IDENTITY CASCADE"))
    try:
        yield db
    finally:
        await db.dispose()


@pytest_asyncio.fixture
async def client(settings: Settings, database: Database) -> AsyncIterator[AsyncClient]:
    app = create_app(settings)
    app.state.database = database

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
        headers={"X-API-Key": TEST_API_KEY},
    ) as ac:
        yield ac


@pytest.fixture
def sample_user_payload() -> dict[str, Any]:
    return {
        "username": "jdoe",
        "email": "jane.doe@example.com",
        "first_name": "Jane",
        "last_name": "Doe",
        "role": "user",
        "active": True,
    }
