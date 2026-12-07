"""Gemini embedding API (default): no model weights in RAM, which keeps small hosts viable."""

from __future__ import annotations

import logging
import math
import re
import time
from collections.abc import Sequence
from typing import Any

from stores.embeddings.EmbeddingEnums import GeminiTaskEnums
from stores.embeddings.EmbeddingInterface import EmbeddingError, EmbeddingInterface

_BATCH = 100  # API limit on inputs per request
_MAX_WAIT_SECONDS = 600  # indexing may wait out per-minute quotas (free tier: 100 texts/min)
_RETRY_IN = re.compile(r"retry in ([\d.]+)s|retryDelay': '(\d+)s", re.I)

log = logging.getLogger(__name__)


def _rate_limited(exc: Exception) -> bool:
    text = str(exc)
    return "429" in text or "RESOURCE_EXHAUSTED" in text


def _retry_after(exc: Exception) -> float:
    m = _RETRY_IN.search(str(exc))
    return float(m.group(1) or m.group(2)) + 1 if m else 30.0


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec] if norm else vec


class GeminiEmbedder(EmbeddingInterface):
    name = "gemini"

    def __init__(self, api_key: str, model: str, dimensions: int = 768) -> None:
        if not api_key:
            raise EmbeddingError("GEMINI_API_KEY is not set")
        from google import genai

        self.model = model
        self.dimensions = dimensions
        self._client = genai.Client(api_key=api_key)

    def _embed(self, texts: Sequence[str], task_type: str, *, wait: bool) -> list[list[float]]:
        from google.genai import types

        config: Any = types.EmbedContentConfig(task_type=task_type, output_dimensionality=self.dimensions)
        out: list[list[float]] = []
        waited = 0.0
        start = 0
        while start < len(texts):
            batch = list(texts[start : start + _BATCH])
            try:
                resp = self._client.models.embed_content(model=self.model, contents=batch, config=config)
            except Exception as exc:
                # Indexing waits out rate limits; live queries fail fast (retrieval falls back to BM25).
                if wait and _rate_limited(exc) and waited < _MAX_WAIT_SECONDS:
                    delay = min(_retry_after(exc), 65.0)
                    log.warning("embedding rate-limited; retry in %.0fs (%d/%d done)", delay, start, len(texts))
                    time.sleep(delay)
                    waited += delay
                    continue
                raise EmbeddingError(f"Gemini embedding failed: {exc}") from exc
            # Truncated (non-3072) Gemini embeddings are not unit length; normalise for cosine.
            out.extend(_l2_normalize(list(e.values)) for e in resp.embeddings)
            start += _BATCH
        return out

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed(texts, GeminiTaskEnums.DOCUMENT.value, wait=True) if texts else []

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], GeminiTaskEnums.QUERY.value, wait=False)[0]
