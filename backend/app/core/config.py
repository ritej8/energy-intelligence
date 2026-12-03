"""Application settings, read from environment variables (and a local .env file)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT = Path(__file__).resolve().parents[3]       # the repository root (energy-intelligence/)


class Settings(BaseSettings):
    # extra="ignore": the same .env also holds GEMINI_API_KEY and other variables
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://energyguard:energyguard@localhost:5432/energyguard"
    # Origins allowed to call the API from a browser (Angular dev server by default).
    # In .env, write it as JSON: CORS_ORIGINS=["http://localhost:4200"]
    cors_origins: list[str] = ["http://localhost:4200"]
    api_prefix: str = "/api/v1"

    # LLM and RAG are optional: without them the API still serves every Phase 3 result.
    llm_enabled: bool = True
    rag_enabled: bool = True
    llm_config_path: Path = ROOT / "config" / "llm.json"
    rag_config_path: Path = ROOT / "config" / "rag.json"
    gemini_api_key: str | None = None      # GEMINI_API_KEY, from the environment or from .env


@lru_cache
def get_settings() -> Settings:
    return Settings()
