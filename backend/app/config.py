from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables (or backend/.env locally)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Twiggy"
    environment: str = "dev"


@lru_cache
def get_settings() -> Settings:
    return Settings()