from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def to_asyncpg_url(url: str) -> str:
    """Accept a URL exactly as Supabase prints it (postgresql:// or postgres://) and add the asyncpg driver."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url[len(prefix) :]
    return url


class Settings(BaseSettings):
    """Application settings loaded from environment / .env.

    Fields without a default are REQUIRED: the app refuses to start without them.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- app ---
    app_name: str = "Probashi Docs"
    api_v1_prefix: str = "/api/v1"
    environment: str = "development"
    cors_origins: list[str] = Field(default_factory=lambda: ["*"])

    # --- required secrets ---
    database_url: str
    jwt_secret_key: str = Field(min_length=32)

    # --- database (Supabase / poolers) ---
    # Optional separate URL for Alembic. Use a direct or *session-mode* connection for migrations.
    migration_database_url: str | None = None
    # Set true ONLY when DATABASE_URL is a transaction-mode pooler (Supabase port 6543): it does not
    # support prepared statements, so they are turned off and the app's own pool is disabled.
    db_transaction_pooler: bool = False
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)

    @field_validator("database_url", "migration_database_url")
    @classmethod
    def _use_asyncpg_driver(cls, value: str | None) -> str | None:
        return to_asyncpg_url(value) if value else value

    # --- auth ---
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # --- LLM ---
    # "openai_compatible" works with free providers (Groq, Google Gemini, OpenRouter, local Ollama):
    # set LLM_BASE_URL, LLM_API_KEY and LLM_MODEL. "anthropic" uses ANTHROPIC_API_KEY (paid).
    llm_provider: Literal["openai_compatible", "anthropic"] = "openai_compatible"
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_api_key: str | None = None
    llm_model: str = "llama-3.3-70b-versatile"
    anthropic_api_key: str | None = None
    llm_max_tokens: int = 1024
    llm_timeout_seconds: float = 60.0
    chat_max_tool_rounds: int = 5
    chat_max_history_messages: int = 20

    # --- embeddings / RAG ---
    embedding_base_url: str = "http://localhost:8080"
    embedding_dim: int = 384
    rag_top_k: int = 4
    rag_min_score: float = 0.78  # cosine similarity; below this = "not found". E5 scores run high (unrelated ~0.7+): calibrate, see README

    # --- seed (demo only: change for any real deployment) ---
    seed_admin_password: str = "admin12345"
    seed_staff_password: str = "staff12345"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
