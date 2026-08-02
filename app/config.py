"""Environment-based application configuration.

All runtime configuration is loaded from environment variables (or a local
`.env` file in development) via pydantic-settings. There are no hardcoded
secrets: connection strings and tunables live in the environment so the same
image runs unchanged in Docker, on Render/Railway, or on a laptop.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_env: str = "development"
    log_level: str = "INFO"
    base_url: str = "http://localhost:8000"

    # Datastores
    database_url: str = (
        "postgresql+asyncpg://shortener:shortener@localhost:5432/shortener"
    )
    redis_url: str = "redis://localhost:6379/0"

    # Rate limiter (token bucket)
    rate_limit_capacity: int = 10
    rate_limit_refill_per_sec: float = 1.0

    # Cache
    cache_ttl_seconds: int = 3600

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}


@lru_cache
def get_settings() -> Settings:
    """Return a process-wide singleton Settings instance."""
    return Settings()
