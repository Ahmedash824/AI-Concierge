"""Owns per-tenant vector stores and retrievers; reloads a retriever after its tenant is re-indexed."""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from app.core.config import Settings
from app.rag.embeddings.base import Embedder
from app.rag.embeddings.factory import create_embedder
from app.rag.indexer import MANIFEST, Indexer, IndexReport, index_dir, read_manifest
from app.rag.retriever import HybridRetriever, RetrievalConfig
from app.rag.vectorstore import VectorStore, open_vector_store
from app.tenants.loader import TenantRegistry

log = logging.getLogger(__name__)


class IndexNotReady(RuntimeError):
    pass


class IndexManager:
    def __init__(
        self,
        settings: Settings,
        registry: TenantRegistry,
        embedder_factory: Callable[[Settings], Embedder] = create_embedder,
    ) -> None:
        self.settings = settings
        self.registry = registry
        self._embedder_factory = embedder_factory
        self._embedder: Embedder | None = None
        self.embedder_error: str | None = None
        self._stores: dict[str, VectorStore] = {}
        self._retrievers: dict[str, tuple[int, HybridRetriever]] = {}
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._guard = threading.Lock()

    @property
    def embedder(self) -> Embedder | None:
        if self._embedder is None and self.embedder_error is None:
            try:
                self._embedder = self._embedder_factory(self.settings)
            except Exception as exc:
                self.embedder_error = str(exc)
                log.warning("embedder unavailable (%s); retrieval will be BM25-only", exc)
        return self._embedder

    def store(self, tenant_id: str) -> VectorStore:
        with self._guard:
            if tenant_id not in self._stores:
                self._stores[tenant_id] = open_vector_store(
                    self.settings.vector_store, self.settings.data_dir, tenant_id
                )
            return self._stores[tenant_id]

    def _retrieval_config(self) -> RetrievalConfig:
        s = self.settings
        return RetrievalConfig(s.retrieval_top_k, s.retrieval_candidates, s.bm25_weight, s.vector_weight, s.rrf_k)

    def retriever(self, tenant_id: str) -> HybridRetriever:
        directory = index_dir(self.settings.data_dir, tenant_id)
        manifest = directory / MANIFEST
        if not manifest.is_file():
            raise IndexNotReady(f"tenant {tenant_id!r} has not been indexed yet")
        mtime = manifest.stat().st_mtime_ns
        cached = self._retrievers.get(tenant_id)
        if cached and cached[0] == mtime:
            return cached[1]
        embedder = self.embedder
        fingerprint = read_manifest(directory).get("embedder")
        if embedder is not None and fingerprint != embedder.fingerprint:
            log.warning("index for %s was built with %s; vector search disabled until re-index", tenant_id, fingerprint)
            embedder = None
        retriever = HybridRetriever.from_dir(directory, self.store(tenant_id), embedder, self._retrieval_config())
        self._retrievers[tenant_id] = (mtime, retriever)
        return retriever

    def reindex(self, tenant_id: str, *, full: bool = False) -> IndexReport:
        tenant = self.registry.get(tenant_id)
        embedder = self.embedder
        if embedder is None:
            raise IndexNotReady(f"cannot index without an embedder: {self.embedder_error}")
        with self._locks[tenant_id]:
            report = Indexer(
                tenant,
                embedder,
                self.store(tenant_id),
                self.settings.data_dir,
                chunk_size=self.settings.chunk_size,
                chunk_overlap=self.settings.chunk_overlap,
            ).run(full=full)
            self._retrievers.pop(tenant_id, None)
            return report

    def status(self, tenant_id: str) -> dict[str, Any]:
        manifest = read_manifest(index_dir(self.settings.data_dir, tenant_id))
        if not manifest:
            return {"indexed": False}
        files = manifest.get("files", {})
        return {
            "indexed": True,
            "updated_at": manifest.get("updated_at"),
            "embedder": manifest.get("embedder"),
            "sources": len(files),
            "chunks": sum(len(f["chunk_ids"]) for f in files.values()),
            "errors": manifest.get("errors", {}),
            "indexing": self._locks[tenant_id].locked(),
        }
