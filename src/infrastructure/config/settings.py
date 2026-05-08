from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SENTINEL_API_KEYS: frozenset[str] = frozenset(
    {
        "change-me-in-env",
        "change-me",
        "changeme",
        "default",
        "secret",
        "password",
    }
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "user-management-api"
    environment: Literal["local", "dev", "staging", "prod", "test"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/users",
        description="Async SQLAlchemy URL. asyncpg for prod, aiosqlite for tests.",
    )
    db_echo: bool = False
    db_pool_size: int = 5
    db_max_overflow: int = 10

    api_key: str = Field(default="change-me-in-env", min_length=8)
    api_key_header: str = "X-API-Key"

    auto_migrate_on_startup: bool | None = None

    cors_origins: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _enforce_prod_safety(self) -> Settings:
        if self.environment in {"prod", "staging"}:
            if self.api_key.lower() in _SENTINEL_API_KEYS:
                raise ValueError(
                    "API_KEY is a sentinel/default value; refusing to boot in "
                    f"environment={self.environment}. Set a strong, unique API_KEY."
                )
            if "*" in self.cors_origins:
                raise ValueError(
                    "CORS_ORIGINS=='*' is forbidden in prod/staging. "
                    "Provide an explicit origin allow-list."
                )
        return self

    @model_validator(mode="after")
    def _resolve_auto_migrate_default(self) -> Settings:
        if self.auto_migrate_on_startup is None:
            object.__setattr__(
                self,
                "auto_migrate_on_startup",
                self.environment in {"local", "test"},
            )
        if self.environment == "prod" and self.auto_migrate_on_startup:
            raise ValueError(
                "AUTO_MIGRATE_ON_STARTUP=true is unsafe in prod (multi-replica race). "
                "Run migrations as a pre-deploy job."
            )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
