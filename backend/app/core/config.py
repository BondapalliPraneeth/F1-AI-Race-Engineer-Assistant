"""Environment-driven configuration. No secrets are hardcoded; see .env.example."""
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_extra="ignore", extra="ignore")

    app_name: str = "ApexMind API"
    environment: str = Field(default="development", description="development | test | production")
    database_url: str = "postgresql+psycopg://apexmind:apexmind@localhost:5432/apexmind"
    cors_origins: str = "http://localhost:5173"
    max_upload_mb: int = 25
    telemetry_store_dir: str = "../data/telemetry_store"
    report_dir: str = "../data/reports"
    fastf1_cache_dir: str = "../data/cache/fastf1"
    log_level: str = "INFO"
    rate_limit_expensive: str = "30/minute"

    # AI provider is optional: without a key the assistant runs in the labelled demo router mode.
    llm_provider: str = "none"  # none | anthropic | openai | groq
    llm_api_key: str | None = None
    llm_model: str | None = None

    @field_validator("database_url")
    @classmethod
    def _use_psycopg3(cls, v: str) -> str:
        """Hosts such as Neon hand out `postgresql://` or `postgres://`; route them to the installed psycopg 3 driver."""
        for old in ("postgresql://", "postgres://"):
            if v.startswith(old):
                return "postgresql+psycopg://" + v[len(old):]
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
