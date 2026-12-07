from __future__ import annotations

from core.config import Settings
from rag.embeddings.base import Embedder, EmbeddingError


def create_embedder(settings: Settings) -> Embedder:
    """Build the embedder selected by `EMBEDDING_PROVIDER`."""
    provider = settings.embedding_provider
    if provider == "gemini":
        from rag.embeddings.gemini import GeminiEmbedder

        return GeminiEmbedder(
            settings.gemini_api_key or "", settings.gemini_embedding_model, settings.embedding_dimensions
        )
    if provider == "local":
        from rag.embeddings.local import LocalE5Embedder

        return LocalE5Embedder(settings.local_embedding_model)
    if provider == "fake":
        from rag.embeddings.fake import HashingEmbedder

        return HashingEmbedder()
    raise EmbeddingError(f"unknown embedding provider {provider!r}")
