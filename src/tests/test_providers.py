from __future__ import annotations

import math

import pytest

from core.config import Settings
from stores.embeddings.EmbeddingInterface import EmbeddingError
from stores.embeddings.EmbeddingProviderFactory import EmbeddingProviderFactory
from stores.llm.LLMInterface import LLMError, Message
from stores.llm.LLMProviderFactory import LLMProviderFactory


def _settings(**kw) -> Settings:
    return Settings(_env_file=None, **{"GEMINI_API_KEY": None, "GROQ_API_KEY": None, **kw})


async def test_fake_llm_complete_and_stream():
    llm = LLMProviderFactory(_settings(LLM_PROVIDER="fake")).create()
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
        LLMProviderFactory(_settings(LLM_PROVIDER=provider)).create()


def test_real_llm_builds_with_key():
    assert LLMProviderFactory(_settings(LLM_PROVIDER="gemini", GEMINI_API_KEY="x")).create().name == "gemini"
    assert LLMProviderFactory(_settings(LLM_PROVIDER="groq", GROQ_API_KEY="x")).create().name == "groq"


def test_gemini_embedder_requires_key():
    with pytest.raises(EmbeddingError):
        EmbeddingProviderFactory(_settings(EMBEDDING_PROVIDER="gemini")).create()


def test_fake_embedder_is_normalized_and_similar():
    emb = EmbeddingProviderFactory(_settings(EMBEDDING_PROVIDER="fake")).create()
    a, b = emb.embed_documents(["pool opening hours", "spa menu prices"])
    q = emb.embed_query("what are the pool hours")
    assert math.isclose(sum(v * v for v in a), 1.0, rel_tol=1e-6)
    dot = lambda x, y: sum(i * j for i, j in zip(x, y, strict=True))  # noqa: E731
    assert dot(q, a) > dot(q, b)
    assert emb.fingerprint == "fake:hashing:256"


def test_vectordb_factory_selects_provider(tmp_path):
    from stores.vectordb.providers.NumpyDBProvider import NumpyDBProvider
    from stores.vectordb.VectorDBProviderFactory import VectorDBProviderFactory

    cfg = _settings(VECTOR_STORE="numpy", DATA_DIR=tmp_path)
    store = VectorDBProviderFactory(cfg).create("hotel-demo")
    assert isinstance(store, NumpyDBProvider)
    store.upsert(["a", "b"], [[1.0, 0.0], [0.0, 1.0]])
    store.flush()
    assert store.query([0.9, 0.1], top_k=1)[0][0] == "a"
    assert (tmp_path / "index" / "hotel-demo").is_dir()
    with pytest.raises(ValueError):
        VectorDBProviderFactory(cfg).create("hotel-demo", provider="qdrant")


def test_unknown_providers_are_rejected():
    with pytest.raises(LLMError):
        LLMProviderFactory(_settings()).create(provider="nope")
    with pytest.raises(EmbeddingError):
        EmbeddingProviderFactory(_settings()).create(provider="nope")
