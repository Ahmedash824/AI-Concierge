from __future__ import annotations

import math

import pytest

from app.core.config import Settings
from app.llm.base import LLMError, Message
from app.llm.factory import create_llm
from app.rag.embeddings.base import EmbeddingError
from app.rag.embeddings.factory import create_embedder


def _settings(**kw) -> Settings:
    return Settings(_env_file=None, **{"gemini_api_key": None, "groq_api_key": None, **kw})


async def test_fake_llm_complete_and_stream():
    llm = create_llm(_settings(llm_provider="fake"))
    msgs = [Message("user", "hello there")]
    done = await llm.complete(msgs, system="be nice")
    assert done.text == "[fake-llm] hello there"
    assert done.usage.output_tokens == 3

    chunks = [c async for c in llm.stream(msgs)]
    assert "".join(c.text for c in chunks).strip() == done.text
    assert chunks[-1].usage is not None


@pytest.mark.parametrize("provider", ["gemini", "groq"])
def test_real_llm_requires_key(provider):
    with pytest.raises(LLMError):
        create_llm(_settings(llm_provider=provider))


def test_real_llm_builds_with_key():
    assert create_llm(_settings(llm_provider="gemini", gemini_api_key="x")).name == "gemini"
    assert create_llm(_settings(llm_provider="groq", groq_api_key="x")).name == "groq"


def test_gemini_embedder_requires_key():
    with pytest.raises(EmbeddingError):
        create_embedder(_settings(embedding_provider="gemini"))


def test_fake_embedder_is_normalized_and_similar():
    emb = create_embedder(_settings(embedding_provider="fake"))
    a, b = emb.embed_documents(["pool opening hours", "spa menu prices"])
    q = emb.embed_query("what are the pool hours")
    assert math.isclose(sum(v * v for v in a), 1.0, rel_tol=1e-6)
    dot = lambda x, y: sum(i * j for i, j in zip(x, y, strict=True))  # noqa: E731
    assert dot(q, a) > dot(q, b)
    assert emb.fingerprint == "fake:hashing:256"
