"""App settings loaded from environment variables / .env (never hardcoded)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Required: e.g. postgresql+psycopg://USER:PASSWORD@localhost:5432/spendwise
    database_url: str


@lru_cache
def get_settings() -> Settings:
    return Settings()
