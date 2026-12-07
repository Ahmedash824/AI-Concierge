"""Creates the per-tenant vector store selected by VECTOR_STORE (auto | chroma | numpy).

Files live under DATA_DIR: `chroma/` (one collection per tenant) or `index/<tenant>/` (numpy).
"""

from __future__ import annotations

from pathlib import Path

from core.config import Settings
from stores.vectordb.VectorDBEnums import VectorDBEnums
from stores.vectordb.VectorDBInterface import VectorDBInterface


def chroma_available() -> bool:
    try:
        import chromadb  # noqa: F401
    except Exception:
        return False
    return True


class VectorDBProviderFactory:
    def __init__(self, config: Settings) -> None:
        self.config = config

    def create(self, tenant_id: str, provider: str | None = None) -> VectorDBInterface:
        try:
            kind = VectorDBEnums(provider or self.config.VECTOR_STORE)
        except ValueError:
            raise ValueError(f"unknown vector store {provider or self.config.VECTOR_STORE!r}") from None
        if kind == VectorDBEnums.AUTO:
            kind = VectorDBEnums.CHROMA if chroma_available() else VectorDBEnums.NUMPY
        data_dir = Path(self.config.DATA_DIR)
        if kind == VectorDBEnums.CHROMA:
            from stores.vectordb.providers.ChromaDBProvider import ChromaDBProvider

            return ChromaDBProvider(data_dir / "chroma", tenant_id)
        from stores.vectordb.providers.NumpyDBProvider import NumpyDBProvider

        return NumpyDBProvider(data_dir / "index" / tenant_id)
