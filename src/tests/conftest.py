from __future__ import annotations

import json
import re
import shutil
from collections.abc import Sequence
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from core.config import Settings
from ingestion.indexer import Indexer
from main import create_app
from models.TenantModel import TenantRegistry
from stores.embeddings.providers.HashingEmbedder import HashingEmbedder
from stores.llm.LLMInterface import Message
from stores.llm.providers.FakeProvider import FakeProvider
from stores.vectordb.providers.NumpyDBProvider import NumpyDBProvider

ROOT = Path(__file__).resolve().parents[2]  # project root
WEBHOOK_URL = "https://hooks.test/reservations"


@pytest.fixture(scope="session")
def workspace(tmp_path_factory) -> Path:
    """Copy of the demo tenants (reservations gets a webhook) with hotel-demo indexed by the fake embedder."""
    ws = tmp_path_factory.mktemp("ws")
    shutil.copytree(ROOT / "tenants", ws / "tenants")
    tfile = ws / "tenants" / "hotel-demo" / "tenant.yaml"
    data = yaml.safe_load(tfile.read_text(encoding="utf-8"))
    for dept in data["departments"]:
        if dept["id"] == "reservations":
            dept["channels"]["webhook"] = WEBHOOK_URL
    tfile.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    registry = TenantRegistry(ws / "tenants")
    for tid in ("hotel-demo", "clinic-demo"):
        Indexer(registry.get(tid), HashingEmbedder(), NumpyDBProvider(ws / "data" / "index" / tid), ws / "data").run()
    return ws


@pytest.fixture
def settings(workspace: Path, tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        ENVIRONMENT="test",
        TENANTS_DIR=workspace / "tenants",
        DATA_DIR=workspace / "data",
        DATABASE_URL=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        LLM_PROVIDER="fake",
        EMBEDDING_PROVIDER="fake",
        VECTOR_STORE="numpy",
        RATE_LIMIT_PER_MINUTE=1000,
        SMTP_HOST=None,
    )


# --- scripted LLM ---------------------------------------------------------------------------------------
def _meta(answered: bool = True, handoff: str | None = None, suggestions: list[str] | None = None) -> str:
    return "\n<<<META>>>" + json.dumps(
        {"answered": answered, "handoff": handoff, "suggestions": suggestions or ["Spa menu", "Dining hours"]}
    )


def _doc_id(user: str, needle: str) -> str:
    """Find the context id of the first doc mentioning `needle` (so tests exercise citation handling)."""
    for m in re.finditer(r'<doc id="(c\d+)"[^>]*>\n(.*?)\n</doc>', user, re.S):
        if needle.lower() in m.group(2).lower():
            return m.group(1)
    return "c1"


def scripted(messages: Sequence[Message], system: str | None) -> str:
    last = messages[-1].content
    if system and system.startswith("You extract"):
        msg = last.lower()
        fields: dict[str, str] = {}
        if "sara" in msg:
            fields["name"] = "Sara Ali"
        if m := re.search(r"\+?\d[\d ]{8,}\d", last):
            fields["phone"] = m.group()
        if "15 jan" in msg:
            fields["check_in"] = "2099-01-15"
        if "18 jan" in msg:
            fields["check_out"] = "2099-01-18"
        if m := re.search(r"(\d+) guests", msg):
            fields["guests"] = m.group(1)
        if "sea view" in msg:
            fields["notes"] = "sea view please"
        intent = "question" if "breakfast" in msg else "provide"
        return json.dumps({"intent": intent, "fields": fields})

    question = re.search(r"<message>\n(.*?)\n</message>", last, re.S)
    q = (question.group(1) if question else last).lower()
    if "book" in q or "احجز" in q:
        return "I'd be glad to help you book a room." + _meta(handoff="reservations", suggestions=[])
    if "check-in" in q or "تشيك" in q:
        cid = _doc_id(last, "3:00")
        if re.search(r"[؀-ۿ]", q):
            return f"تسجيل الوصول يبدأ من الساعة 3:00 عصراً [{cid}]." + _meta(suggestions=["مواعيد الإفطار"])
        return f"Check-in starts at 3:00 PM [{cid}] and check-out is at noon [{cid}, c99]." + _meta()
    if "breakfast" in q:
        return "Breakfast is served from 6:30 AM [c1]." + _meta()
    return "I'm sorry, I don't have that information." + _meta(answered=False, suggestions=[])


@pytest.fixture
def fake_llm() -> FakeProvider:
    return FakeProvider(scripted)


@pytest.fixture
def app(settings: Settings, fake_llm: FakeProvider):
    return create_app(settings, llm=fake_llm)


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c
