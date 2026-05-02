"""Centralized settings loaded from environment variables."""
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # === Required free providers ===
    google_api_key: str
    groq_api_key: str

    # === Optional providers ===
    openrouter_api_key: str | None = None
    anthropic_api_key: str | None = None

    # === Observability ===
    langchain_tracing_v2: bool = False
    langchain_api_key: str | None = None
    langchain_project: str = "sneaker-agent"

    # === App ===
    app_env: Literal["development", "production", "test"] = "development"
    log_level: str = "INFO"
    database_url: str = "sqlite+aiosqlite:///./data/sneaker_agent.db"

    # === Models — match capability to task ===
    qc_model: str = "gemini-2.5-flash"  # vision needed
    order_model: str = "llama-3.3-70b-versatile"  # extraction + multilingual
    router_model: str = "llama-3.1-8b-instant"  # classification only
    report_model: str = "llama-3.3-70b-versatile"  # reasoning + summarization

    # === Limits ===
    qc_timeout_seconds: int = 20
    order_timeout_seconds: int = 10
    max_retries: int = 2


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
