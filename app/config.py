from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, read from environment variables or a .env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "RoomBook API"
    database_url: str = "sqlite:///./roombook.db"

    jwt_secret: str = "dev-only-secret-change-me-in-production-0123456789"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    bcrypt_rounds: int = Field(default=12, ge=4, le=16)

    # Business rules for bookings
    min_booking_minutes: int = 15
    max_booking_minutes: int = 8 * 60
    opening_hour: int = Field(default=8, ge=0, le=23)
    closing_hour: int = Field(default=20, ge=1, le=24)


@lru_cache
def get_settings() -> Settings:
    return Settings()
