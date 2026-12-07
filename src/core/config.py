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

    APP_NAME: str = "AI Concierge"
    VERSION: str = "0.1.0"
    ENVIRONMENT: Literal["dev", "test", "prod"] = "dev"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Paths / storage
    TENANTS_DIR: Path = Path("tenants")
    TENANTS_SEED_DIR: Path | None = None  # copied to TENANTS_DIR on first boot if that is empty (hosted disks)
    DATA_DIR: Path = Path("data")
    DATABASE_URL: str = "sqlite:///./data/concierge.db"

    # LLM
    LLM_PROVIDER: LLMProviderName = "gemini"
    LLM_TEMPERATURE: float = 0.2
    LLM_MAX_TOKENS: int = 700
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-3.6-flash"
    # Optional latency knobs; left unset so the model default applies. Gemini 3.x uses a
    # level ("minimal"/"low"/...), Gemini 2.5 uses a token budget (0 disables thinking).
    GEMINI_THINKING_LEVEL: str | None = None
    GEMINI_THINKING_BUDGET: int | None = None
    GROQ_API_KEY: str | None = None
    GROQ_MODEL: str = "openai/gpt-oss-120b"

    # Embeddings
    EMBEDDING_PROVIDER: EmbeddingProviderName = "gemini"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    EMBEDDING_DIMENSIONS: int = 768
    LOCAL_EMBEDDING_MODEL: str = "intfloat/multilingual-e5-base"

    # Indexing / retrieval
    VECTOR_STORE: Literal["auto", "chroma", "numpy"] = "auto"  # auto = chroma if installed
    CHUNK_SIZE: int = 900
    CHUNK_OVERLAP: int = 150
    RETRIEVAL_TOP_K: int = 5
    RETRIEVAL_CANDIDATES: int = 20
    BM25_WEIGHT: float = 1.0
    VECTOR_WEIGHT: float = 1.0
    RRF_K: int = 60

    # Chat
    MEMORY_TURNS: int = 8
    AUTO_INDEX: bool = True  # index tenants with no (or an outdated) index at startup
    MAX_MESSAGE_CHARS: int = 1000

    # Notifications (email is skipped when SMTP_HOST is empty)
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM: str | None = None
    SMTP_STARTTLS: bool = True
    WEBHOOK_TIMEOUT_SECONDS: float = 8.0

    # Web / security
    PUBLIC_BASE_URL: str | None = None  # e.g. https://concierge.example.com (for QR codes / widget)
    CORS_ORIGINS: list[str] = ["*"]
    ADMIN_PASSWORD_HASH: str | None = None
    SECRET_KEY: str = "change-me"
    RATE_LIMIT_PER_MINUTE: int = 20

    @model_validator(mode="after")
    def _resolve_paths(self) -> Settings:
        self.TENANTS_DIR = resolve_path(self.TENANTS_DIR)
        self.DATA_DIR = resolve_path(self.DATA_DIR)
        if self.TENANTS_SEED_DIR is not None:
            self.TENANTS_SEED_DIR = resolve_path(self.TENANTS_SEED_DIR)
        prefix = "sqlite:///"
        if self.DATABASE_URL.startswith(prefix) and not self.DATABASE_URL.startswith(prefix + "/"):
            target = self.DATABASE_URL[len(prefix) :]
            if target != ":memory:" and not Path(target).is_absolute():
                self.DATABASE_URL = prefix + resolve_path(target).as_posix()
        return self

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
