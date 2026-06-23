from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_WEAK_JWT_SECRETS = {
    "change-me",
    "change-me-in-production",
    "changeme",
    "default",
    "replace-with-at-least-32-random-characters",
    "secret",
    "test-secret",
}


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/notes"
    jwt_secret: str
    jwt_expire_minutes: int = 60 * 24
    cors_origins: str = "http://localhost:5173"

    # Telegram reminders. All optional: when the bot token is unset the integration
    # no-ops, so `make up` and the test suite run without any Telegram configuration.
    # The bot's @username is derived from the token via getMe — no separate env var.
    telegram_bot_token: str = ""
    # Shared secret guarding the internal scheduler endpoint; empty => endpoint is disabled.
    internal_token: str = ""
    # A note's date "arrives" at REMINDER_HOUR in REMINDER_TZ (a zoneinfo key).
    reminder_tz: str = "UTC"
    reminder_hour: int = 9

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("jwt_secret")
    @classmethod
    def validate_jwt_secret(cls, value: str) -> str:
        secret = value.strip()
        if secret.lower() in _WEAK_JWT_SECRETS or len(secret) < 32:
            raise ValueError(
                "JWT_SECRET must be at least 32 characters and must not use a placeholder value"
            )
        return secret


settings = Settings()
