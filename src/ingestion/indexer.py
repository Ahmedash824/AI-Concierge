"""Incremental, hash-based indexing of a tenant's knowledge folder + catalog."""

from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ingestion.catalog_docs import CATALOG_SOURCE, catalog_chunks
from ingestion.chunking import chunk_sections
from ingestion.extraction import SUPPORTED_SUFFIXES, LoaderError, fetch_url, load_file, load_html, read_url_list
from models.db_schemas.chunk import Chunk
from models.TenantModel import Tenant
from stores.embeddings.EmbeddingInterface import EmbeddingInterface
from stores.vectordb.VectorDBInterface import VectorDBInterface

log = logging.getLogger(__name__)

# Bump when loaders/chunking change so existing indexes are rebuilt instead of mixing old and new chunks.
PIPELINE_VERSION = 2
MANIFEST = "manifest.json"
CHUNKS = "chunks.json"


@dataclass
class IndexReport:
    tenant: str
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)
    embedded: int = 0
    total_chunks: int = 0
    full_rebuild: bool = False

    def summary(self) -> str:
        return (
            f"{self.tenant}: +{len(self.added)} added, ~{len(self.updated)} updated, -{len(self.removed)} removed, "
            f"{len(self.unchanged)} unchanged; embedded {self.embedded} chunks; {self.total_chunks} total"
            + (" (full rebuild)" if self.full_rebuild else "")
            + (f"; {len(self.errors)} errors" if self.errors else "")
        )


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def index_dir(data_dir: Path, tenant_id: str) -> Path:
    return Path(data_dir) / "index" / tenant_id


def read_chunks(directory: Path) -> list[Chunk]:
    path = directory / CHUNKS
    if not path.is_file():
        return []
    return [Chunk.from_dict(d) for d in json.loads(path.read_text(encoding="utf-8"))]


def read_manifest(directory: Path) -> dict[str, Any]:
    path = directory / MANIFEST
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


class Indexer:
    def __init__(
        self,
        tenant: Tenant,
        embedder: EmbeddingInterface,
        store: VectorDBInterface,
        data_dir: Path,
        *,
        chunk_size: int = 900,
        chunk_overlap: int = 150,
    ) -> None:
        self.tenant = tenant
        self.embedder = embedder
        self.store = store
        self.dir = index_dir(data_dir, tenant.id)
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    # --- source discovery -------------------------------------------------------------------------
    def _local_files(self) -> list[Path]:
        kdir = self.tenant.knowledge_dir
        if not kdir.is_dir():
            return []
        return sorted(
            p
            for p in kdir.rglob("*")
            if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES and not p.name.startswith(".")
        )

    def _sources(self) -> dict[str, tuple[str, Any]]:
        """Map source name -> (content hash, loader thunk)."""
        sources: dict[str, tuple[str, Any]] = {}
        kdir = self.tenant.knowledge_dir
        for path in self._local_files():
            rel = path.relative_to(kdir).as_posix()
            if path.suffix.lower() == ".urls":
                for url in read_url_list(path):
                    sources[f"url:{url}"] = ("", url)  # hashed after fetching
                continue
            sources[rel] = (_sha(path.read_bytes()), path)
        catalog_file = self.tenant.root / "catalog.yaml"
        if catalog_file.is_file():
            langs = ",".join(self.tenant.config.languages).encode()
            sources[CATALOG_SOURCE] = (_sha(catalog_file.read_bytes() + langs), None)
        return sources

    def _chunks_for(self, source: str, target: Any, prefetched: str | None) -> list[Chunk]:
        if source == CATALOG_SOURCE:
            return catalog_chunks(self.tenant.catalog, list(self.tenant.config.languages))
        sections = load_html(prefetched or "", target) if source.startswith("url:") else load_file(target)
        return chunk_sections(sections, source, size=self.chunk_size, overlap=self.chunk_overlap)

    @property
    def _pipeline(self) -> str:
        return f"v{PIPELINE_VERSION}:{self.chunk_size}:{self.chunk_overlap}"

    def is_stale(self) -> bool:
        """Compare the manifest with the files on disk. Web pages are not fetched, only the list of URLs."""
        manifest = read_manifest(self.dir)
        if manifest.get("embedder") != self.embedder.fingerprint or manifest.get("pipeline") != self._pipeline:
            return True
        indexed = {name: entry["hash"] for name, entry in manifest.get("files", {}).items()}
        sources = {name: digest for name, (digest, _) in self._sources().items()}
        return indexed.keys() != sources.keys() or any(d and d != indexed[name] for name, d in sources.items())

    # --- main entry ---------------------------------------------------------------------------------
    def run(self, *, full: bool = False) -> IndexReport:
        report = IndexReport(tenant=self.tenant.id)
        manifest = read_manifest(self.dir)
        old_files: dict[str, dict[str, Any]] = manifest.get("files", {})
        old_chunks = {c.id: c for c in read_chunks(self.dir)}

        pipeline = self._pipeline
        if full or manifest.get("embedder") != self.embedder.fingerprint or manifest.get("pipeline") != pipeline:
            report.full_rebuild = True
            self.store.reset()
            old_files, old_chunks = {}, {}

        new_files: dict[str, dict[str, Any]] = {}
        new_chunks: dict[str, Chunk] = {}
        for source, (digest, target) in self._sources().items():
            fetched = None
            try:
                if source.startswith("url:"):
                    fetched = fetch_url(target)
                    digest = _sha(fetched.encode())
                previous = old_files.get(source)
                if previous and previous["hash"] == digest and all(cid in old_chunks for cid in previous["chunk_ids"]):
                    new_files[source] = previous
                    new_chunks.update({cid: old_chunks[cid] for cid in previous["chunk_ids"]})
                    report.unchanged.append(source)
                    continue
                chunks = self._chunks_for(source, target, fetched)
            except Exception as exc:  # loader, parse or network error: keep the last good version
                report.errors[source] = str(exc) if isinstance(exc, LoaderError) else f"{type(exc).__name__}: {exc}"
                log.warning("indexing %s failed: %s", source, exc)
                if source in old_files:
                    new_files[source] = old_files[source]
                    kept = [cid for cid in old_files[source]["chunk_ids"] if cid in old_chunks]
                    new_chunks.update({cid: old_chunks[cid] for cid in kept})
                continue
            (report.updated if source in old_files else report.added).append(source)
            new_files[source] = {"hash": digest, "chunk_ids": [c.id for c in chunks]}
            new_chunks.update({c.id: c for c in chunks})

        report.removed = sorted(set(old_files) - set(new_files))

        # Sync the vector store: delete stale vectors, embed anything missing (new, changed, or lost).
        stored = self.store.ids()
        stale = sorted(stored - set(new_chunks))
        self.store.delete(stale)
        missing = [c for cid, c in new_chunks.items() if cid not in stored]
        if missing:
            vectors = self.embedder.embed_documents([c.search_text for c in missing])
            self.store.upsert([c.id for c in missing], vectors)
        self.store.flush()
        report.embedded = len(missing)
        report.total_chunks = len(new_chunks)

        _atomic_write_json(self.dir / CHUNKS, [c.to_dict() for c in new_chunks.values()])
        _atomic_write_json(
            self.dir / MANIFEST,
            {
                "tenant": self.tenant.id,
                "embedder": self.embedder.fingerprint,
                "pipeline": pipeline,
                "updated_at": datetime.now(UTC).isoformat(),
                "files": new_files,
                "errors": report.errors,
            },
        )
        log.info(report.summary())
        return report
