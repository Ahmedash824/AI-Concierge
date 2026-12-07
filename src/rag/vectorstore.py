"""Per-tenant vector stores. Chroma (persistent) when installed, else a small numpy store.

Both hold only ids + embeddings; chunk text/metadata live in the tenant's `chunks.json`, which also
feeds BM25, so the two retrievers always see the same corpus.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
from abc import ABC, abstractmethod
from collections.abc import Sequence
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)


class VectorStore(ABC):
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


class NumpyVectorStore(VectorStore):
    """Brute-force cosine search; fine for the few thousand chunks a single client has."""

    def __init__(self, directory: Path) -> None:
        self.dir = Path(directory)
        self._ids: list[str] = []
        self._matrix = np.zeros((0, 0), dtype=np.float32)
        self._lock = threading.RLock()
        self._load()

    @property
    def _files(self) -> tuple[Path, Path]:
        return self.dir / "vectors.npy", self.dir / "vector_ids.json"

    def _load(self) -> None:
        mat_path, ids_path = self._files
        if mat_path.is_file() and ids_path.is_file():
            self._matrix = np.load(mat_path)
            self._ids = json.loads(ids_path.read_text(encoding="utf-8"))

    def flush(self) -> None:
        with self._lock:
            self.dir.mkdir(parents=True, exist_ok=True)
            mat_path, ids_path = self._files
            tmp = mat_path.with_suffix(".tmp.npy")
            np.save(tmp, self._matrix)
            os.replace(tmp, mat_path)
            ids_path.write_text(json.dumps(self._ids), encoding="utf-8")

    def upsert(self, ids: Sequence[str], embeddings: Sequence[Sequence[float]]) -> None:
        with self._lock:
            if not ids:
                return
            new = np.asarray(embeddings, dtype=np.float32)
            norms = np.linalg.norm(new, axis=1, keepdims=True)
            new = new / np.where(norms == 0, 1, norms)
            self.delete(ids)
            self._matrix = new if self._matrix.size == 0 else np.vstack([self._matrix, new])
            self._ids.extend(ids)

    def delete(self, ids: Sequence[str]) -> None:
        with self._lock:
            drop = set(ids)
            keep = [i for i, cid in enumerate(self._ids) if cid not in drop]
            if len(keep) != len(self._ids):
                self._matrix = self._matrix[keep] if keep else np.zeros((0, 0), dtype=np.float32)
                self._ids = [self._ids[i] for i in keep]

    def query(self, embedding: Sequence[float], top_k: int) -> list[tuple[str, float]]:
        with self._lock:
            if not self._ids:
                return []
            q = np.asarray(embedding, dtype=np.float32)
            q = q / (np.linalg.norm(q) or 1.0)
            sims = self._matrix @ q
            k = min(top_k, len(self._ids))
            idx = np.argpartition(-sims, k - 1)[:k]
            idx = idx[np.argsort(-sims[idx])]
            return [(self._ids[i], float(sims[i])) for i in idx]

    def ids(self) -> set[str]:
        return set(self._ids)

    def reset(self) -> None:
        with self._lock:
            self._ids, self._matrix = [], np.zeros((0, 0), dtype=np.float32)


class ChromaVectorStore(VectorStore):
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


def chroma_available() -> bool:
    try:
        import chromadb  # noqa: F401
    except Exception:
        return False
    return True


def open_vector_store(kind: str, data_dir: Path, tenant_id: str) -> VectorStore:
    if kind == "auto":
        kind = "chroma" if chroma_available() else "numpy"
    if kind == "chroma":
        return ChromaVectorStore(Path(data_dir) / "chroma", tenant_id)
    if kind == "numpy":
        return NumpyVectorStore(Path(data_dir) / "index" / tenant_id)
    raise ValueError(f"unknown vector store {kind!r}")
