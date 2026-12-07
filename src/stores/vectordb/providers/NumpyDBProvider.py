"""Small brute-force numpy store: no extra dependency (used where Chroma isn't installable)."""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from stores.vectordb.VectorDBInterface import VectorDBInterface


class NumpyDBProvider(VectorDBInterface):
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
