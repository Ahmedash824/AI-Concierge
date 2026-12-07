"""Vector store contract. Indexing and retrieval depend only on `VectorDBInterface`.

Stores hold only ids + embeddings; chunk text/metadata live in the tenant's `chunks.json`, which also
feeds BM25, so the two retrievers always see the same corpus.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence


class VectorDBInterface(ABC):
    """Per-tenant vector index: ids + embeddings only (chunk text lives in chunks.json)."""

    @abstractmethod
    def upsert(self, ids: Sequence[str], embeddings: Sequence[Sequence[float]]) -> None: ...

    @abstractmethod
    def delete(self, ids: Sequence[str]) -> None: ...

    @abstractmethod
    def query(self, embedding: Sequence[float], top_k: int) -> list[tuple[str, float]]:
        """Return (id, cosine similarity) best first."""

    @abstractmethod
    def ids(self) -> set[str]: ...

    @abstractmethod
    def reset(self) -> None: ...

    def flush(self) -> None:  # noqa: B027 - optional hook
        """Persist pending changes (no-op for stores that write through)."""
