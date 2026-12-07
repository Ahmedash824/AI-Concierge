from __future__ import annotations

import json

from fastapi.testclient import TestClient

from main import create_app
from models.db_schemas import ChatTurn


def chat(client, message, **kw):
    resp = client.post("/api/v1/hotel-demo/chat", json={"message": message, **kw})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_grounded_answer_with_sources_and_logging(client, app):
    body = chat(client, "What time is check-in?")
    assert body["answer"] == "Check-in starts at 3:00 PM and check-out is at noon."
    assert body["language"] == "en" and body["answered"] is True
    assert any(s["cited"] for s in body["sources"])
    assert len(body["sources"]) == 5
    assert [a["label"] for a in body["suggested_actions"]] == ["Spa menu", "Dining hours"]
    with app.state.db.session_factory() as db:
        turn = db.get(ChatTurn, body["turn_id"])
        assert turn.question == "What time is check-in?"
        assert len(turn.retrieved_chunk_ids) == 5
        assert turn.output_tokens and turn.latency_ms is not None


def test_arabic_reply_and_prompt(client, fake_llm):
    body = chat(client, "امتى ميعاد التشيك إن؟")
    assert body["language"] == "ar"
    assert body["answer"].startswith("تسجيل الوصول")
    system = fake_llm.calls[-1][1]
    assert "reply in Arabic" in system and "Sahar Bay" in system


def test_unknown_offers_handoff(client):
    body = chat(client, "Do you have a helicopter pad?")
    assert body["answered"] is False
    assert body["suggested_actions"][-1]["type"] == "handoff"


def test_memory_is_bounded_and_used(client, fake_llm):
    sid = "sess-memory-01"
    chat(client, "What time is check-in?", session_id=sid)
    chat(client, "Do you have a helicopter pad?", session_id=sid)
    history = fake_llm.calls[-1][0]
    assert history[0].content == "What time is check-in?"  # stored without context/citations
    assert "[c" not in history[1].content


def test_short_message_uses_session_language(client):
    sid = "sess-lang-0001"
    chat(client, "امتى ميعاد التشيك إن؟", session_id=sid)
    body = chat(client, "ok", session_id=sid)
    assert body["language"] == "ar"


def test_streaming_sse(client):
    with client.stream(
        "POST", "/api/v1/hotel-demo/chat", json={"message": "What time is check-in?", "stream": True}
    ) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        events = [
            (block.split("\n")[0][7:], json.loads(block.split("\n")[1][6:]))
            for block in r.read().decode().strip().split("\n\n")
        ]
    tokens = "".join(d["t"] for e, d in events if e == "token")
    done = events[-1]
    assert done[0] == "done" and done[1]["answer"] == tokens.strip()
    assert done[1]["first_token_ms"] is not None


def test_card_numbers_are_refused_and_masked(client, app):
    body = chat(client, "my card is 4111 1111 1111 1111")
    assert "card" in body["answer"].lower()
    with app.state.db.session_factory() as db:
        assert "4111" not in db.get(ChatTurn, body["turn_id"]).question


def test_rate_limit(settings, fake_llm):
    settings.RATE_LIMIT_PER_MINUTE = 2
    with TestClient(create_app(settings, llm=fake_llm)) as c:
        codes = [c.post("/api/v1/hotel-demo/chat", json={"message": "hi"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_validation(client):
    assert client.post("/api/v1/hotel-demo/chat", json={"message": ""}).status_code == 422
    assert client.post("/api/v1/hotel-demo/chat", json={"message": "hi", "session_id": "../x"}).status_code == 422
    assert client.post("/api/v1/nope/chat", json={"message": "hi"}).status_code == 404


def test_second_tenant_chat(client):
    resp = client.post("/api/v1/clinic-demo/chat", json={"message": "hello there friend"})
    assert resp.status_code == 200
