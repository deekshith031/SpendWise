"""App settings loaded from environment variables / .env (never hardcoded)."""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SECRET_KEY_MIN_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Required: e.g. postgresql+psycopg://USER:PASSWORD@localhost:5432/spendwise
    database_url: str

    # Required: signs the session cookie. Generate with
    #   python -c "import secrets; print(secrets.token_urlsafe(48))"
    secret_key: str
    session_max_age_seconds: int = 7 * 24 * 60 * 60
    # Set COOKIE_SECURE=true when serving over HTTPS.
    cookie_secure: bool = False

    @field_validator("secret_key")
    @classmethod
    def check_secret_key(cls, value: str) -> str:
        if len(value) < SECRET_KEY_MIN_LENGTH:
            raise ValueError(
                f"SECRET_KEY must be at least {SECRET_KEY_MIN_LENGTH} characters."
            )
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
