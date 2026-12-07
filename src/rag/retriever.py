"""Hybrid BM25 + dense retrieval fused with weighted Reciprocal Rank Fusion (from the reference project)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from rank_bm25 import BM25Okapi

from ingestion.indexer import read_chunks
from ingestion.normalize import tokenize
from models.db_schemas.chunk import Chunk, RetrievedChunk
from stores.embeddings.EmbeddingInterface import EmbeddingInterface
from stores.vectordb.VectorDBInterface import VectorDBInterface

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RetrievalConfig:
    top_k: int = 5
    candidates: int = 20
    bm25_weight: float = 1.0
    vector_weight: float = 1.0
    rrf_k: int = 60


def rrf_fuse(
    ranked_lists: dict[str, list[tuple[str, float]]], weights: dict[str, float], rrf_k: int = 60
) -> list[tuple[str, float, dict[str, float]]]:
    """Weighted RRF: score(d) = sum_i w_i / (k + rank_i(d))."""
    fused: dict[str, float] = {}
    detail: dict[str, dict[str, float]] = {}
    for name, results in ranked_lists.items():
        w = weights.get(name, 1.0)
        for rank, (cid, native) in enumerate(results, start=1):
            fused[cid] = fused.get(cid, 0.0) + w / (rrf_k + rank)
            detail.setdefault(cid, {})[name] = native
    ordered = sorted(fused.items(), key=lambda kv: kv[1], reverse=True)
    return [(cid, score, {**detail[cid], "rrf": score}) for cid, score in ordered]


class HybridRetriever:
    def __init__(
        self,
        chunks: list[Chunk],
        store: VectorDBInterface | None,
        embedder: EmbeddingInterface | None,
        config: RetrievalConfig | None = None,
    ) -> None:
        self.chunks = {c.id: c for c in chunks}
        self._order = list(self.chunks)
        self.store = store
        self.embedder = embedder
        self.config = config or RetrievalConfig()
        tokens = [tokenize(c.search_text) for c in chunks]
        self._bm25 = BM25Okapi(tokens) if chunks and any(tokens) else None
        self.last_error: str | None = None

    @classmethod
    def from_dir(
        cls,
        directory: Path,
        store: VectorDBInterface | None,
        embedder: EmbeddingInterface | None,
        config: RetrievalConfig | None = None,
    ) -> HybridRetriever:
        return cls(read_chunks(directory), store, embedder, config)

    def bm25_search(self, query: str, k: int) -> list[tuple[str, float]]:
        if self._bm25 is None:
            return []
        q = tokenize(query)
        if not q:
            return []
        scores = self._bm25.get_scores(q)
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
        return [(self._order[i], float(scores[i])) for i in ranked if scores[i] > 0]

    def vector_search(self, query: str, k: int) -> list[tuple[str, float]]:
        if self.store is None or self.embedder is None or not self.chunks:
            return []
        try:
            vec = self.embedder.embed_query(query)
            return [(cid, s) for cid, s in self.store.query(vec, k) if cid in self.chunks]
        except Exception as exc:  # degrade to BM25-only rather than failing the chat
            self.last_error = str(exc)
            log.warning("vector search failed, using BM25 only: %s", exc)
            return []

    def search(self, query: str, top_k: int | None = None) -> list[RetrievedChunk]:
        cfg = self.config
        k = top_k or cfg.top_k
        lists = {
            "bm25": self.bm25_search(query, cfg.candidates),
            "vector": self.vector_search(query, cfg.candidates),
        }
        fused = rrf_fuse(lists, {"bm25": cfg.bm25_weight, "vector": cfg.vector_weight}, cfg.rrf_k)
        return [RetrievedChunk(chunk=self.chunks[cid], score=s, scores=d) for cid, s, d in fused[:k]]
