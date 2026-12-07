"""Deterministic hashing embedder for tests and offline runs (bag of hashed tokens)."""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Sequence

from stores.embeddings.EmbeddingInterface import EmbeddingInterface

_TOKEN = re.compile(r"\w+", re.UNICODE)


class HashingEmbedder(EmbeddingInterface):
    name = "fake"
    model = "hashing"

    def __init__(self, dimensions: int = 256) -> None:
        self.dimensions = dimensions

    def _vec(self, text: str) -> list[float]:
        vec = [0.0] * self.dimensions
        for tok in _TOKEN.findall(text.lower()):
            h = int.from_bytes(hashlib.md5(tok.encode()).digest()[:4], "little")
            vec[h % self.dimensions] += 1.0
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec] if norm else vec

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)
