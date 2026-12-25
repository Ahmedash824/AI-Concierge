"""Owns per-tenant vector stores and retrievers; reloads a retriever after its tenant is re-indexed."""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from core.config import Settings
from ingestion.indexer import MANIFEST, Indexer, IndexReport, index_dir, read_manifest
from models.TenantModel import TenantRegistry
from services.retrieval_service import HybridRetriever, RetrievalConfig
from stores.embeddings.EmbeddingInterface import EmbeddingInterface
from stores.embeddings.EmbeddingProviderFactory import EmbeddingProviderFactory
from stores.vectordb.VectorDBInterface import VectorDBInterface
from stores.vectordb.VectorDBProviderFactory import VectorDBProviderFactory

log = logging.getLogger(__name__)


class IndexNotReady(RuntimeError):
    pass


class IndexManager:
    def __init__(
        self,
        settings: Settings,
        registry: TenantRegistry,
        embedder_factory: Callable[[Settings], EmbeddingInterface] | None = None,
    ) -> None:
        self.settings = settings
        self.registry = registry
        self._embedder_factory = embedder_factory or (lambda cfg: EmbeddingProviderFactory(cfg).create())
        self._vectordb_factory = VectorDBProviderFactory(settings)
        self._embedder: EmbeddingInterface | None = None
        self.embedder_error: str | None = None
        self._stores: dict[str, VectorDBInterface] = {}
        self._retrievers: dict[str, tuple[int, HybridRetriever]] = {}
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._guard = threading.Lock()

    @property
    def embedder(self) -> EmbeddingInterface | None:
        if self._embedder is None and self.embedder_error is None:
            try:
                self._embedder = self._embedder_factory(self.settings)
            except Exception as exc:
                self.embedder_error = str(exc)
                log.warning("embedder unavailable (%s); retrieval will be BM25-only", exc)
        return self._embedder

    def store(self, tenant_id: str) -> VectorDBInterface:
        with self._guard:
            if tenant_id not in self._stores:
                self._stores[tenant_id] = self._vectordb_factory.create(tenant_id)
            return self._stores[tenant_id]

    def _retrieval_config(self) -> RetrievalConfig:
        s = self.settings
        return RetrievalConfig(s.RETRIEVAL_TOP_K, s.RETRIEVAL_CANDIDATES, s.BM25_WEIGHT, s.VECTOR_WEIGHT, s.RRF_K)

    def retriever(self, tenant_id: str) -> HybridRetriever:
        directory = index_dir(self.settings.DATA_DIR, tenant_id)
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

    def _indexer(self, tenant_id: str, embedder: EmbeddingInterface) -> Indexer:
        return Indexer(
            self.registry.get(tenant_id),
            embedder,
            self.store(tenant_id),
            self.settings.DATA_DIR,
            chunk_size=self.settings.CHUNK_SIZE,
            chunk_overlap=self.settings.CHUNK_OVERLAP,
        )

    def is_stale(self, tenant_id: str) -> bool:
        """True if re-indexing would change something (False when it can't run for lack of an embedder)."""
        embedder = self.embedder
        return embedder is not None and self._indexer(tenant_id, embedder).is_stale()

    def reindex(self, tenant_id: str, *, full: bool = False) -> IndexReport:
        embedder = self.embedder
        if embedder is None:
            raise IndexNotReady(f"cannot index without an embedder: {self.embedder_error}")
        with self._locks[tenant_id]:
            report = self._indexer(tenant_id, embedder).run(full=full)
            self._retrievers.pop(tenant_id, None)
            return report

    def status(self, tenant_id: str) -> dict[str, Any]:
        manifest = read_manifest(index_dir(self.settings.DATA_DIR, tenant_id))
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
