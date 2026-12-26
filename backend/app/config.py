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
    openrouter_api_key: str = ""
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = ""
    llm_max_steps: int = 8  # tool rounds per user message
    llm_max_tokens: int = 700  # longest reply
    llm_reasoning: dict = {"enabled": True}  # OpenRouter "reasoning" setting
    port: int = 8000  # Render sets PORT
    static_dir: str = "../frontend/dist"  # the built React app; /app/static in Docker

    @property
    def sqlalchemy_url(self) -> str:
        """Neon gives postgresql://...; SQLAlchemy needs to be told to use psycopg 3."""
        url = self.database_url
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url

    @property
    def mcp_internal_url(self) -> str:
        """Genie reaches the MCP server inside the same container."""
        return f"http://127.0.0.1:{self.port}/mcp"


@lru_cache
def get_settings() -> Settings:
    return Settings()