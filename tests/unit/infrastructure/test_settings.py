"""Settings prod-safety validator tests."""

from __future__ import annotations

import pytest

from src.infrastructure.config.settings import Settings


class TestApiKeySentinelAbort:
    # Only sentinels with len >= 8 — shorter ones are rejected by the
    # min_length=8 Field validator before reaching the model_validator.
    @pytest.mark.parametrize(
        "sentinel", ["change-me-in-env", "change-me", "changeme", "password"]
    )
    @pytest.mark.parametrize("environment", ["prod", "staging"])
    def test_rejects_sentinel_api_key_in_prod_or_staging(
        self, sentinel: str, environment: str
    ) -> None:
        with pytest.raises(ValueError, match="API_KEY is a sentinel"):
            Settings(
                environment=environment,  # type: ignore[arg-type]
                api_key=sentinel,
                database_url="postgresql+asyncpg://x:x@h/db",
            )

    def test_accepts_sentinel_in_local(self) -> None:
        # Local dev needs the convenience.
        s = Settings(
            environment="local",
            api_key="change-me-in-env",
            database_url="postgresql+asyncpg://x:x@h/db",
        )
        assert s.api_key == "change-me-in-env"

    def test_accepts_strong_key_in_prod(self) -> None:
        s = Settings(
            environment="prod",
            api_key="a-strong-and-unique-prod-key-1234567890",
            database_url="postgresql+asyncpg://x:x@h/db",
            auto_migrate_on_startup=False,
        )
        assert s.environment == "prod"


class TestCorsWildcardAbort:
    def test_rejects_wildcard_origin_in_prod(self) -> None:
        with pytest.raises(ValueError, match="CORS_ORIGINS=='\\*' is forbidden"):
            Settings(
                environment="prod",
                api_key="a-strong-prod-key-1234567890abc",
                cors_origins=["*"],
                database_url="postgresql+asyncpg://x:x@h/db",
                auto_migrate_on_startup=False,
            )

    def test_allows_wildcard_in_local(self) -> None:
        s = Settings(environment="local", cors_origins=["*"])
        assert "*" in s.cors_origins


class TestAutoMigrateProdAbort:
    def test_rejects_auto_migrate_true_in_prod(self) -> None:
        with pytest.raises(ValueError, match="AUTO_MIGRATE_ON_STARTUP=true is unsafe"):
            Settings(
                environment="prod",
                api_key="a-strong-prod-key-1234567890abc",
                auto_migrate_on_startup=True,
                database_url="postgresql+asyncpg://x:x@h/db",
            )

    def test_default_auto_migrate_false_in_prod(self) -> None:
        s = Settings(
            environment="prod",
            api_key="a-strong-prod-key-1234567890abc",
            database_url="postgresql+asyncpg://x:x@h/db",
        )
        assert s.auto_migrate_on_startup is False

    def test_default_auto_migrate_true_in_local(self) -> None:
        s = Settings(environment="local")
        assert s.auto_migrate_on_startup is True

    def test_default_auto_migrate_true_in_test(self) -> None:
        s = Settings(environment="test")
        assert s.auto_migrate_on_startup is True

    def test_default_auto_migrate_false_in_staging(self) -> None:
        s = Settings(
            environment="staging",
            api_key="a-strong-staging-key-1234567890",
            database_url="postgresql+asyncpg://x:x@h/db",
        )
        assert s.auto_migrate_on_startup is False
