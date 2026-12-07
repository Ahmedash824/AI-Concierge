from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from core.config import Settings
from evaluation.run import evaluate, load_golden
from ingestion.indexer import Indexer, read_chunks
from models.TenantModel import TenantRegistry
from services.index_service import IndexManager, IndexNotReady
from services.retrieval_service import HybridRetriever, rrf_fuse
from stores.embeddings.providers.HashingEmbedder import HashingEmbedder
from stores.vectordb.providers.NumpyDBProvider import NumpyDBProvider

ROOT = Path(__file__).resolve().parents[2]  # project root

TENANT_YAML = """
id: acme
name: {en: Acme}
greeting: {en: Hi}
departments: [{id: desk, name: {en: Desk}}]
"""


class CountingEmbedder(HashingEmbedder):
    def __init__(self) -> None:
        super().__init__()
        self.embedded = 0

    def embed_documents(self, texts):
        self.embedded += len(texts)
        return super().embed_documents(texts)


@pytest.fixture
def tenant_dir(tmp_path: Path) -> Path:
    root = tmp_path / "tenants" / "acme"
    (root / "knowledge").mkdir(parents=True)
    (root / "tenant.yaml").write_text(TENANT_YAML, encoding="utf-8")
    (root / "knowledge" / "pools.md").write_text(
        "# Pools\n\n## Lagoon\nThe lagoon pool opens at 8 AM.", encoding="utf-8"
    )
    (root / "knowledge" / "spa.md").write_text("# Spa\n\nThe spa opens at 10 AM daily.", encoding="utf-8")
    return tmp_path


def _indexer(tenant_dir: Path, emb: CountingEmbedder) -> Indexer:
    tenant = TenantRegistry(tenant_dir / "tenants").get("acme")
    return Indexer(tenant, emb, NumpyDBProvider(tenant_dir / "data" / "index" / "acme"), tenant_dir / "data")


def test_incremental_indexing(tenant_dir):
    emb = CountingEmbedder()
    r1 = _indexer(tenant_dir, emb).run()
    assert sorted(r1.added) == ["pools.md", "spa.md"] and r1.full_rebuild
    first = emb.embedded

    r2 = _indexer(tenant_dir, emb).run()
    assert sorted(r2.unchanged) == ["pools.md", "spa.md"] and emb.embedded == first

    kdir = tenant_dir / "tenants" / "acme" / "knowledge"
    (kdir / "spa.md").write_text("# Spa\n\nThe spa opens at 9 AM daily.", encoding="utf-8")
    (kdir / "pools.md").unlink()
    (kdir / "gym.txt").write_text("Gym open 24 hours.", encoding="utf-8")
    r3 = _indexer(tenant_dir, emb).run()
    assert r3.updated == ["spa.md"] and r3.removed == ["pools.md"] and r3.added == ["gym.txt"]
    assert emb.embedded == first + 2

    chunks = read_chunks(tenant_dir / "data" / "index" / "acme")
    assert {c.source for c in chunks} == {"spa.md", "gym.txt"}
    store = NumpyDBProvider(tenant_dir / "data" / "index" / "acme")
    assert store.ids() == {c.id for c in chunks}


def test_broken_file_keeps_last_good_version(tenant_dir):
    emb = CountingEmbedder()
    _indexer(tenant_dir, emb).run()
    (tenant_dir / "tenants" / "acme" / "knowledge" / "spa.md").write_bytes(b"\xff\xfe\xfa not utf8")
    report = _indexer(tenant_dir, emb).run()
    assert "spa.md" in report.errors
    assert any(c.source == "spa.md" for c in read_chunks(tenant_dir / "data" / "index" / "acme"))


def test_catalog_is_indexed(tenant_dir):
    (tenant_dir / "tenants" / "acme" / "catalog.yaml").write_text(
        "items:\n  - {id: tea, category: drinks, title: {en: Mint Tea, ar: شاي بالنعناع}, price_from: 50, currency: EGP}\n",
        encoding="utf-8",
    )
    _indexer(tenant_dir, CountingEmbedder()).run()
    chunks = [c for c in read_chunks(tenant_dir / "data" / "index" / "acme") if c.source == "catalog.yaml"]
    assert {c.lang for c in chunks} == {"en", "ar"}
    assert any("from 50 EGP" in c.text and "staff will confirm" in c.text for c in chunks)


def test_rrf_fuse_prefers_agreement():
    fused = rrf_fuse({"bm25": [("a", 9), ("b", 5)], "vector": [("b", 0.9), ("c", 0.8)]}, {"bm25": 1, "vector": 1})
    assert [cid for cid, _, _ in fused][0] == "b"
    assert set(fused[0][2]) == {"bm25", "vector", "rrf"}


def test_manager_reloads_after_reindex(tenant_dir):
    settings = Settings(_env_file=None, DATA_DIR=tenant_dir / "data", VECTOR_STORE="numpy", EMBEDDING_PROVIDER="fake")
    mgr = IndexManager(settings, TenantRegistry(tenant_dir / "tenants"))
    with pytest.raises(IndexNotReady):
        mgr.retriever("acme")
    mgr.reindex("acme")
    assert "8 AM" in mgr.retriever("acme").search("lagoon pool hours")[0].chunk.text
    kdir = tenant_dir / "tenants" / "acme" / "knowledge"
    (kdir / "pools.md").write_text("# Pools\n\n## Lagoon\nThe lagoon pool opens at 7 AM.", encoding="utf-8")
    mgr.reindex("acme")
    assert "7 AM" in mgr.retriever("acme").search("lagoon pool hours")[0].chunk.text
    assert mgr.status("acme")["chunks"] == 2


def test_hotel_demo_golden_bm25_floor(tmp_path):
    """Keyless regression guard: BM25 alone must stay above the 0.85 target (real embeddings add on top)."""
    shutil.copytree(ROOT / "tenants" / "hotel-demo", tmp_path / "tenants" / "hotel-demo")
    tenant = TenantRegistry(tmp_path / "tenants").get("hotel-demo")
    Indexer(tenant, HashingEmbedder(), NumpyDBProvider(tmp_path / "idx"), tmp_path / "data").run()
    retriever = HybridRetriever.from_dir(tmp_path / "data" / "index" / "hotel-demo", None, None)
    report = evaluate(retriever, load_golden(tenant.root / "eval" / "golden.yaml"), k=5)
    assert report.recall("en") >= 0.85, report.format()
    assert report.recall("ar") >= 0.85, report.format()
