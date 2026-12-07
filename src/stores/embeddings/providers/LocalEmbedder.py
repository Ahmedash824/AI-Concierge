"""Optional local multilingual-e5 embedder (needs `requirements-local.txt`, ~1 GB RAM)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from stores.embeddings.EmbeddingEnums import E5PrefixEnums
from stores.embeddings.EmbeddingInterface import EmbeddingError, EmbeddingInterface


class LocalEmbedder(EmbeddingInterface):
    name = "local"

    def __init__(self, model: str = "intfloat/multilingual-e5-base") -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbeddingError(
                "sentence-transformers is not installed; pip install -r requirements-local.txt"
            ) from exc
        self.model = model
        self._st: Any = SentenceTransformer(model)
        self.dimensions = int(self._st.get_sentence_embedding_dimension())

    def _encode(self, texts: list[str]) -> list[list[float]]:
        return self._st.encode(texts, normalize_embeddings=True, batch_size=32).tolist()

    # e5 models expect "passage: " / "query: " prefixes.
    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._encode([E5PrefixEnums.DOCUMENT.value + t for t in texts]) if texts else []

    def embed_query(self, text: str) -> list[float]:
        return self._encode([E5PrefixEnums.QUERY.value + text])[0]
