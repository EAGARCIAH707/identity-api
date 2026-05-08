"""Integration-test fixtures.

Inherits ``pg_container``, ``pg_url``, ``settings`` and ``database`` from
the top-level ``tests/conftest.py`` — the api and integration suites share
the same session-scoped Postgres container, the same migrated schema, and
the same TRUNCATE-between-tests isolation. The aliases ``integration_*``
exist for callsite clarity in deeper repository tests, nothing more.
"""

from __future__ import annotations

import pytest

from src.infrastructure.config.settings import Settings
from src.infrastructure.persistence.sqlalchemy.session import Database


@pytest.fixture
def integration_settings(settings: Settings) -> Settings:
    return settings


@pytest.fixture
def integration_database(database: Database) -> Database:
    return database
