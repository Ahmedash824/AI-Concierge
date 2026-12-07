"""Embedding contract. Indexing and retrieval depend only on `EmbeddingInterface`."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence


class EmbeddingError(RuntimeError):
    pass


class EmbeddingInterface(ABC):
    name: str
    model: str
    dimensions: int

    @abstractmethod
    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed passages for indexing."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Embed a search query (some models use a different task/prefix for queries)."""

    @property
    def fingerprint(self) -> str:
        """Identifies the vector space; an index built with a different fingerprint must be rebuilt."""
        return f"{self.name}:{self.model}:{self.dimensions}"
