from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Section:
    """A logical piece of a source document before chunking."""

    text: str
    title: str | None = None  # heading / breadcrumb
    page: int | None = None


@dataclass
class Chunk:
    id: str
    text: str  # original text, shown to the LLM and (in debug) to users
    source: str  # path relative to the tenant's knowledge dir, or "catalog.yaml"
    lang: str
    section: str | None = None
    page: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Chunk:
        return cls(**data)

    @property
    def search_text(self) -> str:
        """Text used for BM25 and embeddings: section breadcrumb + body."""
        return f"{self.section}\n{self.text}" if self.section else self.text


@dataclass
class RetrievedChunk:
    chunk: Chunk
    score: float
    scores: dict[str, float] = field(default_factory=dict)  # bm25 / vector / rrf ranks & scores
