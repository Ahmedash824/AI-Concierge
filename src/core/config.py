"""Application settings. Everything deployment-specific comes from the environment or `src/.env`.

Relative paths (TENANTS_DIR, DATA_DIR, a relative SQLite DATABASE_URL, …) are resolved against the
PROJECT ROOT (the folder that contains `src/`), never the current directory, so every command behaves
the same wherever it is started from.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SRC_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = SRC_DIR.parent
ENV_FILE = SRC_DIR / ".env"


def resolve_path(value: Path | str, base: Path = PROJECT_ROOT) -> Path:
    """Relative paths are resolved against the project root; absolute ones are kept."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else (base / path).resolve()


LLMProviderName = Literal["gemini", "groq", "extractive", "fake"]
EmbeddingProviderName = Literal["gemini", "local", "fake"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ENV_FILE), env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AI Concierge"
    version: str = "0.1.0"
    environment: Literal["dev", "test", "prod"] = "dev"
    debug: bool = False
    log_level: str = "INFO"

    # Paths / storage
    tenants_dir: Path = Path("tenants")
    tenants_seed_dir: Path | None = None  # copied to TENANTS_DIR on first boot if that is empty (hosted disks)
    data_dir: Path = Path("data")
    database_url: str = "sqlite:///./data/concierge.db"

    # LLM
    llm_provider: LLMProviderName = "gemini"
    llm_temperature: float = 0.2
    llm_max_tokens: int = 700
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.6-flash"
    # Optional latency knobs; left unset so the model default applies. Gemini 3.x uses a
    # level ("minimal"/"low"/...), Gemini 2.5 uses a token budget (0 disables thinking).
    gemini_thinking_level: str | None = None
    gemini_thinking_budget: int | None = None
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"

    # Embeddings
    embedding_provider: EmbeddingProviderName = "gemini"
    gemini_embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768
    local_embedding_model: str = "intfloat/multilingual-e5-base"

    # Indexing / retrieval
    vector_store: Literal["auto", "chroma", "numpy"] = "auto"  # auto = chroma if installed
    chunk_size: int = 900
    chunk_overlap: int = 150
    retrieval_top_k: int = 5
    retrieval_candidates: int = 20
    bm25_weight: float = 1.0
    vector_weight: float = 1.0
    rrf_k: int = 60

    # Chat
    memory_turns: int = 8
    auto_index: bool = True  # index tenants with no (or an outdated) index at startup
    max_message_chars: int = 1000

    # Notifications (email is skipped when SMTP_HOST is empty)
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_starttls: bool = True
    webhook_timeout_seconds: float = 8.0

    # Web / security
    public_base_url: str | None = None  # e.g. https://concierge.example.com (for QR codes / widget)
    cors_origins: list[str] = ["*"]
    admin_password_hash: str | None = None
    secret_key: str = "change-me"
    rate_limit_per_minute: int = 20

    @model_validator(mode="after")
    def _resolve_paths(self) -> Settings:
        self.tenants_dir = resolve_path(self.tenants_dir)
        self.data_dir = resolve_path(self.data_dir)
        if self.tenants_seed_dir is not None:
            self.tenants_seed_dir = resolve_path(self.tenants_seed_dir)
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix) and not self.database_url.startswith(prefix + "/"):
            target = self.database_url[len(prefix) :]
            if target != ":memory:" and not Path(target).is_absolute():
                self.database_url = prefix + resolve_path(target).as_posix()
        return self

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
