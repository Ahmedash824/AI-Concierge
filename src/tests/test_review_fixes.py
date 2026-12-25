"""Regression tests: masking, spoofed client IPs, accidental cancellation, health, stale indexes, webhook secrets."""

from __future__ import annotations

import re
import shutil
import time

import pytest
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from core.security import hash_password, webhook_secret
from ingestion import indexer
from main import create_app
from models.db_schemas import ChatTurn
from services.fields import contains_sensitive, mask_sensitive
from services.indexing_jobs import needs_index
from stores.llm.LLMInterface import LLMError
from stores.llm.providers.FakeProvider import FakeProvider
from tests.conftest import ROOT


def say(client, text, sid, **kw):
    r = client.post("/api/v1/hotel-demo/chat", json={"message": text, "session_id": sid, **kw})
    assert r.status_code == 200, r.text
    return r.json()


# --- masking ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("card 4111 1111 1111 1111 ok", "card [redacted] ok"),
        ("بطاقتي ٤١١١ ١١١١ ١١١١ ١١١١", "بطاقتي [redacted]"),
        ("4111-1111-1111-1111 123", "[redacted]"),  # card followed by its CVV
        ("my cvv is 123", "my cvv is [redacted]"),
        ("passport number A1234567", "passport number [redacted]"),
        ("الرقم القومي ٢٩٠٠١٠١١٢٣٤٥٦٧", "الرقم القومي [redacted]"),
    ],
)
def test_sensitive_numbers_are_masked(text, masked):
    assert contains_sensitive(text)
    assert mask_sensitive(text) == masked


@pytest.mark.parametrize("text", ["call +20 100 555 1234", "15/01/2027, 2 guests", "is a credit card accepted?"])
def test_ordinary_messages_are_not_masked(text):
    assert not contains_sensitive(text) and mask_sensitive(text) == text


def test_sensitive_numbers_never_reach_the_database_or_subject(client, app):
    say(client, "٤١١١ ١١١١ ١١١١ ١١١١", "sess-mask-0001")
    say(client, "my cvv is 987", "sess-mask-0002")
    r = say(client, "Massage, card 4111 1111 1111 1111", "sess-mask-0003", action="handoff:spa")
    assert r["handoff"]["subject"] == "Massage, card [redacted]"
    with app.state.db.session_factory() as db:
        stored = " ".join(t.question for t in db.query(ChatTurn))
    assert "٤" not in stored and "987" not in stored and "4111" not in stored


# --- client IP behind proxies -----------------------------------------------------------------------------
def test_spoofed_forwarded_for_does_not_bypass_login_limit(settings, fake_llm):
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    trusted = re.search(r"^ENV FORWARDED_ALLOW_IPS=(\S+)", dockerfile, re.M).group(1)
    assert "forwarded-allow-ips" not in dockerfile
    settings.ADMIN_PASSWORD_HASH = hash_password("a-long-password")
    app = create_app(settings, llm=fake_llm)
    with TestClient(app):
        client = TestClient(ProxyHeadersMiddleware(app, trusted_hosts=trusted), client=("172.17.0.1", 5000))

        def login(forwarded_for: str) -> int:
            return client.post(
                "/api/admin/login", json={"password": "x"}, headers={"X-Forwarded-For": forwarded_for}
            ).status_code

        # the proxy appends the real address (5.5.5.5) to whatever the attacker sent
        assert [login(f"9.9.9.{i}, 5.5.5.5") for i in range(10)] == [401] * 8 + [429] * 2
        assert login("6.6.6.6") == 401  # other visitors are not affected


# --- cancelling a request ---------------------------------------------------------------------------------
def confirming(client, app, sid):
    say(client, "", sid, action="handoff:spa")
    st = app.state.sessions.get("hotel-demo", sid).data["handoff"]
    st.update(stage="confirming", asked=None, notes_done=True)


@pytest.mark.parametrize("text", ["no change the date", "لا غير التاريخ", "don't send", "no, not right", "no wait"])
def test_a_no_that_says_more_keeps_the_request(client, app, text):
    confirming(client, app, "sess-keep-0001")
    assert say(client, text, "sess-keep-0001")["handoff"]["status"] == "confirming"


@pytest.mark.parametrize(
    "text", ["no", "No thanks", "cancel", "cancel my booking", "never mind", "لا", "إلغاء", "لا شكراً"]
)
def test_a_clear_no_cancels(client, app, text):
    confirming(client, app, "sess-drop-0001")
    assert say(client, text, "sess-drop-0001")["handoff"]["status"] == "cancelled"


def test_no_preference_while_collecting_keeps_the_request(client, app):
    sid = "sess-pref-0001"
    say(client, "", sid, action="handoff:spa")
    app.state.sessions.get("hotel-demo", sid).data["handoff"]["asked"] = "time"
    assert say(client, "no preference, 5pm", sid)["handoff"]["status"] == "collecting"


def test_cancel_button_works_when_asked_for_notes(client, app):
    sid = "sess-notes-0001"
    say(client, "", sid, action="handoff:spa")
    app.state.sessions.get("hotel-demo", sid).data["handoff"]["asked"] = "notes"
    assert say(client, "Cancel", sid)["handoff"]["status"] == "cancelled"


# --- health -----------------------------------------------------------------------------------------------
def test_health_reports_llm_failure_and_recovery(settings):
    broken = True

    def reply(_messages, _system):
        if broken:
            raise LLMError("401 API key not valid")
        return "Hello."

    with TestClient(create_app(settings, llm=FakeProvider(reply))) as client:
        say(client, "What time is check-in?", "sess-health-001")
        body = client.get("/health").json()
        assert (body["status"], body["llm"]) == ("degraded", "error")
        broken = False
        say(client, "What time is check-in?", "sess-health-001")
        assert client.get("/health").json()["status"] == "ok"


def test_health_reports_failed_index(client, app):
    app.state.index_jobs["hotel-demo"] = {"status": "error"}
    body = client.get("/health").json()
    assert body["status"] == "degraded" and body["index_errors"] == ["hotel-demo"]
    app.state.index_jobs["hotel-demo"] = {"status": "running"}
    assert client.get("/health").json()["status"] == "ok"


# --- stale indexes ----------------------------------------------------------------------------------------
def test_changes_made_while_stopped_are_indexed_at_startup(settings, fake_llm, workspace, tmp_path, monkeypatch):
    shutil.copytree(workspace, tmp_path / "ws")
    settings.TENANTS_DIR, settings.DATA_DIR = tmp_path / "ws" / "tenants", tmp_path / "ws" / "data"
    state = create_app(settings, llm=fake_llm).state
    tid = "clinic-demo"
    assert not needs_index(state, tid)

    extra = settings.TENANTS_DIR / tid / "knowledge" / "extra.md"
    extra.write_text("# Extra\nBrand new fact.", encoding="utf-8")
    assert needs_index(state, tid)  # added
    state.indexes.reindex(tid)
    assert not needs_index(state, tid)
    extra.write_text("# Extra\nCorrected fact.", encoding="utf-8")
    assert needs_index(state, tid)  # edited
    state.indexes.reindex(tid)
    extra.unlink()
    assert needs_index(state, tid)  # deleted
    state.indexes.reindex(tid)
    monkeypatch.setattr(indexer, "PIPELINE_VERSION", indexer.PIPELINE_VERSION + 1)
    assert needs_index(state, tid)  # chunking changed


def test_unreadable_knowledge_does_not_block_startup(settings, fake_llm, workspace, tmp_path):
    shutil.copytree(workspace, tmp_path / "ws")
    settings.TENANTS_DIR, settings.DATA_DIR = tmp_path / "ws" / "tenants", tmp_path / "ws" / "data"
    (settings.TENANTS_DIR / "clinic-demo" / "knowledge" / "sites.urls").write_bytes(b"\xff\xfe\x00bad")
    with TestClient(create_app(settings, llm=fake_llm)) as client:
        for _ in range(100):
            body = client.get("/health").json()
            if body["index_errors"]:
                break
            time.sleep(0.1)
        assert body["status"] == "degraded" and body["index_errors"] == ["clinic-demo"]


# --- webhooks ---------------------------------------------------------------------------------------------
def test_webhook_secret_is_per_tenant():
    a, b = webhook_secret("key", "hotel-demo"), webhook_secret("key", "clinic-demo")
    assert a != b and "key" not in (a, b)
