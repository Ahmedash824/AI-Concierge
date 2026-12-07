from __future__ import annotations

import shutil
import time

import pytest
import yaml
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import hash_password, make_token, verify_password, verify_token
from app.main import create_app

PASSWORD = "correct horse battery"
HDR = {"X-Concierge-Admin": "1"}


def test_password_and_token_roundtrip():
    h = hash_password(PASSWORD)
    assert h.startswith("scrypt:") and "$" not in h
    assert verify_password(PASSWORD, h) and not verify_password("nope", h)
    assert not verify_password(PASSWORD, None) and not verify_password(PASSWORD, "garbage")
    tok = make_token("s3cret", password_hash=h)
    assert verify_token(tok, "s3cret", password_hash=h)
    assert not verify_token(tok, "other", password_hash=h)
    assert not verify_token(tok, "s3cret", password_hash=hash_password("changed password"))
    assert not verify_token(make_token("s3cret", ttl_seconds=-1), "s3cret")
    assert not verify_token(tok[:-2] + "xx", "s3cret", password_hash=h)


@pytest.fixture
def admin_ws(workspace, tmp_path):
    """A private copy of tenants + index, because these tests write to tenant files."""
    ws = tmp_path / "ws"
    shutil.copytree(workspace / "tenants", ws / "tenants")
    shutil.copytree(workspace / "data" / "index", ws / "data" / "index")
    return ws


@pytest.fixture
def admin_client(admin_ws, fake_llm, tmp_path):
    settings = Settings(
        _env_file=None,
        environment="test",
        tenants_dir=admin_ws / "tenants",
        data_dir=admin_ws / "data",
        database_url=f"sqlite:///{(tmp_path / 'admin.db').as_posix()}",
        llm_provider="fake",
        embedding_provider="fake",
        vector_store="numpy",
        rate_limit_per_minute=1000,
        admin_password_hash=hash_password(PASSWORD),
        secret_key="test-secret",
        public_base_url="https://concierge.example.com",
    )
    with TestClient(create_app(settings, llm=fake_llm)) as c:
        yield c


def login(c: TestClient) -> None:
    assert c.post("/api/admin/login", json={"password": PASSWORD}).status_code == 200


def wait_for_job(c: TestClient, tenant: str = "hotel-demo") -> dict:
    for _ in range(100):
        job = c.get(f"/api/admin/tenants/{tenant}/knowledge").json()["job"]
        if job and job["status"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("re-index did not finish")


def test_admin_requires_login(admin_client):
    c = admin_client
    assert c.get("/admin").status_code == 200
    assert c.get("/api/admin/tenants").status_code == 401
    assert c.post("/api/admin/login", json={"password": "wrong"}).status_code == 401
    login(c)
    assert c.get("/api/admin/tenants").status_code == 200
    # writes need the custom header (CSRF guard on top of the SameSite cookie)
    assert c.post("/api/admin/tenants/hotel-demo/reindex").status_code == 403
    c.post("/api/admin/logout", headers=HDR)
    assert c.get("/api/admin/tenants").status_code == 401


def test_login_lockout_counts_failures_only(admin_client):
    c = admin_client
    for _ in range(3):
        login(c)
    for _ in range(8):
        assert c.post("/api/admin/login", json={"password": "wrong"}).status_code == 401
    assert c.post("/api/admin/login", json={"password": PASSWORD}).status_code == 429


def test_admin_disabled_without_hash(client):
    assert client.post("/api/admin/login", json={"password": "x"}).status_code == 503


def test_catalog_edit_and_reindex_reach_chat_without_restart(admin_client):
    c = admin_client
    login(c)
    detail = c.get("/api/admin/tenants/hotel-demo").json()
    catalog = detail["catalog"]
    catalog["items"].append(
        {
            "id": "stargazing-dinner",
            "category": "dining",
            "title": {"en": "Stargazing Desert Dinner", "ar": "عشاء تحت النجوم في الصحراء"},
            "description": {
                "en": "A five-course dinner among the dunes with a telescope guide.",
                "ar": "عشاء من خمسة أطباق",
            },
            "price_from": 4200,
            "currency": "EGP",
            "department": "restaurant",
        }
    )
    r = c.put("/api/admin/tenants/hotel-demo/catalog", json=catalog, headers=HDR)
    assert r.status_code == 200, r.text
    job = wait_for_job(c)
    assert job["status"] == "done", job

    # the public catalog and the chat retrieval both see the new item, same process
    items = c.get("/api/v1/hotel-demo/catalog").json()["items"]
    assert any(i["id"] == "stargazing-dinner" for i in items)
    out = c.post(
        "/api/v1/hotel-demo/chat", json={"message": "stargazing desert dinner telescope", "session_id": "admin-test-1"}
    ).json()
    assert "stargazing" in str(out).lower(), out


def test_invalid_catalog_is_rejected_and_file_untouched(admin_client, admin_ws):
    c = admin_client
    login(c)
    path = admin_ws / "tenants" / "hotel-demo" / "catalog.yaml"
    before = path.read_text(encoding="utf-8")
    bad = {"categories": [], "items": [{"id": "x", "category": "nope", "title": {"en": "X"}, "department": "ghost"}]}
    r = c.put("/api/admin/tenants/hotel-demo/catalog", json=bad, headers=HDR)
    assert r.status_code == 422
    assert path.read_text(encoding="utf-8") == before


def test_config_edit_roundtrip(admin_client, admin_ws):
    c = admin_client
    login(c)
    cfg = c.get("/api/admin/tenants/hotel-demo").json()["config"]
    cfg["tagline"]["en"] = "Sun, sea and silence"
    assert c.put("/api/admin/tenants/hotel-demo/config", json=cfg, headers=HDR).status_code == 200
    assert c.get("/api/v1/hotel-demo/config").json()["tagline"]["en"] == "Sun, sea and silence"
    saved = yaml.safe_load((admin_ws / "tenants" / "hotel-demo" / "tenant.yaml").read_text(encoding="utf-8"))
    assert saved["tagline"]["ar"]  # untouched fields survive
    assert (admin_ws / "tenants" / "hotel-demo" / "tenant.yaml.bak").is_file()
    cfg["id"] = "other"
    assert c.put("/api/admin/tenants/hotel-demo/config", json=cfg, headers=HDR).status_code == 422


def test_knowledge_upload_delete_and_reindex(admin_client, admin_ws):
    c = admin_client
    login(c)
    files = {
        "files": (
            "Late Night Menu!.md",
            b"# Late night\n\nThe moonlight bar serves saffron tea until 2 AM.",
            "text/markdown",
        )
    }
    r = c.post("/api/admin/tenants/hotel-demo/knowledge", files=files, headers=HDR)
    assert r.json() == {"saved": ["Late-Night-Menu.md"]}
    assert c.post("/api/admin/tenants/hotel-demo/reindex", headers=HDR).json()["status"] == "running"
    assert wait_for_job(c)["status"] == "done"
    out = c.post("/api/v1/hotel-demo/chat", json={"message": "saffron tea moonlight bar", "session_id": "admin-test-2"})
    assert out.status_code == 200
    status = c.get("/api/admin/tenants/hotel-demo/knowledge").json()["index"]
    assert status["sources"] >= 10

    bad = {"files": ("run.exe", b"MZ", "application/octet-stream")}
    assert c.post("/api/admin/tenants/hotel-demo/knowledge", files=bad, headers=HDR).status_code == 415
    assert c.delete("/api/admin/tenants/hotel-demo/knowledge/..%2Ftenant.yaml", headers=HDR).status_code in (400, 404)
    assert c.delete("/api/admin/tenants/hotel-demo/knowledge/Late-Night-Menu.md", headers=HDR).status_code == 200
    assert not (admin_ws / "tenants" / "hotel-demo" / "knowledge" / "Late-Night-Menu.md").exists()
    assert (admin_ws / "tenants" / "hotel-demo" / "tenant.yaml").exists()


def test_image_upload(admin_client, admin_ws):
    c = admin_client
    login(c)
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
    r = c.post("/api/admin/tenants/hotel-demo/assets", files={"file": ("My Room.PNG", png, "image/png")}, headers=HDR)
    assert r.json()["path"] == "assets/My-Room.png"
    assert c.get(r.json()["url"]).status_code == 200


def test_requests_conversations_stats_and_status(admin_client):
    c = admin_client
    login(c)
    sid = "admin-flow-1"
    for msg in [
        "What time is check-in?",
        "Do you have a helipad?",
        "I want to book a room",
        "Sara Ali +20 100 555 1234",
        "15 jan to 18 jan, 2 guests",
        "no",
        "yes",
    ]:
        assert c.post("/api/v1/hotel-demo/chat", json={"message": msg, "session_id": sid}).status_code == 200

    convs = c.get("/api/admin/tenants/hotel-demo/conversations").json()
    assert convs[0]["session_id"] == sid and convs[0]["turns"] == 7
    assert convs[0]["first_question"] == "What time is check-in?"
    turns = c.get(f"/api/admin/tenants/hotel-demo/conversations/{sid}").json()
    assert len(turns) == 7

    reqs = c.get("/api/admin/tenants/hotel-demo/requests?department=reservations&status=new").json()
    assert len(reqs) == 1
    ref = reqs[0]["reference"]
    r = c.patch(f"/api/admin/tenants/hotel-demo/requests/{ref}", json={"status": "done"}, headers=HDR)
    assert r.json()["status"] == "done"
    assert c.get("/api/admin/tenants/hotel-demo/requests?status=new").json() == []
    assert (
        c.patch(f"/api/admin/tenants/hotel-demo/requests/{ref}", json={"status": "bogus"}, headers=HDR).status_code
        == 422
    )

    stats = c.get("/api/admin/tenants/hotel-demo/stats?days=7").json()
    assert stats["totals"]["messages"] == 7
    assert stats["totals"]["conversations"] == 1
    assert stats["handoffs_per_department"] == {"reservations": 1}
    assert any("helipad" in q["question"] for q in stats["unanswered_questions"])
    assert len(stats["per_day"]) == 7 and sum(d["messages"] for d in stats["per_day"]) == 7


def test_qr_codes_and_embed(admin_client):
    c = admin_client
    login(c)
    png = c.get("/api/admin/tenants/hotel-demo/qr.png")
    assert png.status_code == 200 and png.content.startswith(b"\x89PNG")
    assert png.headers["x-qr-url"] == "https://concierge.example.com/t/hotel-demo"
    svg = c.get("/api/admin/tenants/hotel-demo/qr.svg")
    assert svg.status_code == 200 and b"<svg" in svg.content
    embed = c.get("/api/admin/tenants/hotel-demo/embed").json()
    assert embed["widget_snippet"] == (
        '<script src="https://concierge.example.com/widget.js" data-tenant="hotel-demo" async></script>'
    )


def test_first_boot_seeds_tenants_and_indexes_them(workspace, fake_llm, tmp_path):
    disk = tmp_path / "disk"
    settings = Settings(
        _env_file=None,
        environment="test",
        tenants_dir=disk / "tenants",
        tenants_seed_dir=workspace / "tenants",
        data_dir=disk,
        database_url=f"sqlite:///{(tmp_path / 'boot.db').as_posix()}",
        llm_provider="fake",
        embedding_provider="fake",
        vector_store="numpy",
    )
    with TestClient(create_app(settings, llm=fake_llm)) as c:
        assert (disk / "tenants" / "hotel-demo" / "tenant.yaml").is_file()
        for _ in range(200):
            jobs = c.app.state.index_jobs
            if jobs and all(j["status"] != "running" for j in jobs.values()):
                break
            time.sleep(0.05)
        assert {j["reason"] for j in jobs.values()} == {"startup"}
        assert jobs["hotel-demo"]["status"] == "done", jobs
        r = c.post("/api/v1/hotel-demo/chat", json={"message": "What time is check-in?", "session_id": "boot-test-1"})
        assert "3:00" in r.json()["answer"]
    # second boot: nothing to do
    with TestClient(create_app(settings, llm=fake_llm)) as c:
        assert c.app.state.index_jobs == {}
