"""Gemini embedding API (default): no model weights in RAM, which keeps small hosts viable."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from app.rag.embeddings.base import Embedder, EmbeddingError

_BATCH = 100  # API limit on inputs per request


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec] if norm else vec


class GeminiEmbedder(Embedder):
    name = "gemini"

    def __init__(self, api_key: str, model: str, dimensions: int = 768) -> None:
        if not api_key:
            raise EmbeddingError("GEMINI_API_KEY is not set")
        from google import genai

        self.model = model
        self.dimensions = dimensions
        self._client = genai.Client(api_key=api_key)

    def _embed(self, texts: Sequence[str], task_type: str) -> list[list[float]]:
        from google.genai import types

        config: Any = types.EmbedContentConfig(task_type=task_type, output_dimensionality=self.dimensions)
        out: list[list[float]] = []
        try:
            for start in range(0, len(texts), _BATCH):
                resp = self._client.models.embed_content(
                    model=self.model, contents=list(texts[start : start + _BATCH]), config=config
                )
                # Truncated (non-3072) Gemini embeddings are not unit length; normalise for cosine.
                out.extend(_l2_normalize(list(e.values)) for e in resp.embeddings)
        except Exception as exc:
            raise EmbeddingError(f"Gemini embedding failed: {exc}") from exc
        return out

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed(texts, "RETRIEVAL_DOCUMENT") if texts else []

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]
