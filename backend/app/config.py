from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables (or backend/.env locally)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Twiggy"
    environment: str = "dev"
    database_url: str
    enforce_open_hours: bool = True
    simulation_speed: float = 10.0  # 1 real minute = this many simulated minutes
    public_host: str | None = None  # e.g. "twiggy-genie.onrender.com"; allowed to reach /mcp

    @property
    def sqlalchemy_url(self) -> str:
        """Neon gives postgresql://...; SQLAlchemy needs to be told to use psycopg 3."""
        url = self.database_url
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()