"""Creates the embedder selected by EMBEDDING_PROVIDER (gemini | local | fake)."""

from __future__ import annotations

from core.config import Settings
from stores.embeddings.EmbeddingEnums import EmbeddingEnums
from stores.embeddings.EmbeddingInterface import EmbeddingError, EmbeddingInterface


class EmbeddingProviderFactory:
    def __init__(self, config: Settings) -> None:
        self.config = config

    def create(self, provider: str | None = None) -> EmbeddingInterface:
        cfg = self.config
        try:
            kind = EmbeddingEnums(provider or cfg.EMBEDDING_PROVIDER)
        except ValueError:
            raise EmbeddingError(f"unknown embedding provider {provider or cfg.EMBEDDING_PROVIDER!r}") from None

        if kind == EmbeddingEnums.GEMINI:
            from stores.embeddings.providers.GeminiEmbedder import GeminiEmbedder

            return GeminiEmbedder(cfg.GEMINI_API_KEY or "", cfg.GEMINI_EMBEDDING_MODEL, cfg.EMBEDDING_DIMENSIONS)
        if kind == EmbeddingEnums.LOCAL:
            from stores.embeddings.providers.LocalEmbedder import LocalEmbedder

            return LocalEmbedder(cfg.LOCAL_EMBEDDING_MODEL)
        from stores.embeddings.providers.HashingEmbedder import HashingEmbedder

        return HashingEmbedder()
