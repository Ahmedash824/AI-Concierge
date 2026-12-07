"""ChromaDB (embedded, persistent) vector store — the default in Docker / production."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from pathlib import Path

from stores.vectordb.VectorDBInterface import VectorDBInterface

log = logging.getLogger(__name__)


class ChromaDBProvider(VectorDBInterface):
    """Persistent Chroma collection per tenant (`t_<tenant>`), cosine distance."""

    def __init__(self, directory: Path, tenant_id: str) -> None:
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        self._client = chromadb.PersistentClient(
            path=str(directory), settings=ChromaSettings(anonymized_telemetry=False)
        )
        self._name = "t_" + re.sub(r"[^a-zA-Z0-9_-]", "_", tenant_id)[:60]
        self._col = self._get()

    def _get(self):  # noqa: ANN202
        return self._client.get_or_create_collection(
            self._name, metadata={"hnsw:space": "cosine"}, embedding_function=None
        )

    def upsert(self, ids: Sequence[str], embeddings: Sequence[Sequence[float]]) -> None:
        for start in range(0, len(ids), 500):
            self._col.upsert(
                ids=list(ids[start : start + 500]), embeddings=[list(e) for e in embeddings[start : start + 500]]
            )

    def delete(self, ids: Sequence[str]) -> None:
        if ids:
            self._col.delete(ids=list(ids))

    def query(self, embedding: Sequence[float], top_k: int) -> list[tuple[str, float]]:
        n = self._col.count()
        if n == 0:
            return []
        res = self._col.query(query_embeddings=[list(embedding)], n_results=min(top_k, n), include=["distances"])
        return [(cid, 1.0 - float(d)) for cid, d in zip(res["ids"][0], res["distances"][0], strict=True)]

    def ids(self) -> set[str]:
        return set(self._col.get(include=[])["ids"])

    def reset(self) -> None:
        self._client.delete_collection(self._name)
        self._col = self._get()
