from __future__ import annotations

from core.config import Settings
from rag.embeddings.base import Embedder, EmbeddingError


def create_embedder(settings: Settings) -> Embedder:
    """Build the embedder selected by `EMBEDDING_PROVIDER`."""
    provider = settings.EMBEDDING_PROVIDER
    if provider == "gemini":
        from rag.embeddings.gemini import GeminiEmbedder

        return GeminiEmbedder(
            settings.GEMINI_API_KEY or "", settings.GEMINI_EMBEDDING_MODEL, settings.EMBEDDING_DIMENSIONS
        )
    if provider == "local":
        from rag.embeddings.local import LocalE5Embedder

        return LocalE5Embedder(settings.LOCAL_EMBEDDING_MODEL)
    if provider == "fake":
        from rag.embeddings.fake import HashingEmbedder

        return HashingEmbedder()
    raise EmbeddingError(f"unknown embedding provider {provider!r}")
