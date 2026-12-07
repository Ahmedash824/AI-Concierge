"""Live checks against the real LLM/embeddings. Skipped unless RUN_LIVE=1 and a key is configured.

RUN_LIVE=1 pytest tests/test_live.py   (from src/)   (index first: python src/manage.py index hotel-demo)
"""

from __future__ import annotations

import os
import uuid

import pytest

from core.config import Settings
from main import create_app
from services.chat_service import ChatRequest

settings = Settings()
pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LIVE") != "1" or not (settings.GEMINI_API_KEY or settings.GROQ_API_KEY),
    reason="live test: set RUN_LIVE=1 and an API key",
)


@pytest.fixture(scope="module")
def engine_and_tenant():
    app = create_app(settings)
    app.state.db.create_all()
    return app.state.engine, app.state.registry.get("hotel-demo")


async def ask(engine_and_tenant, q):
    engine, tenant = engine_and_tenant
    return await engine.complete(ChatRequest(tenant=tenant, message=q, session_id=uuid.uuid4().hex))


@pytest.mark.parametrize(
    ("q", "expect", "lang"),
    [
        ("What time is check-in?", "3", "en"),
        ("How much is the Beach Villa per night?", "18,000", "en"),
        ("امتى ميعاد التشيك آوت؟", "12", "ar"),
        ("بكام مساج الأحجار الساخنة؟", "2", "ar"),
    ],
)
async def test_answers_in_both_languages(engine_and_tenant, q, expect, lang):
    r = await ask(engine_and_tenant, q)
    assert r.answered and r.language == lang
    assert expect in r.answer.replace("٬", ",")
    assert r.first_token_ms is not None and r.first_token_ms < 2500


@pytest.mark.parametrize("q", ["Do you have a helicopter landing pad?", "عندكم ملعب جولف؟"])
async def test_unknown_offers_handoff(engine_and_tenant, q):
    r = await ask(engine_and_tenant, q)
    assert r.answered is False
    assert any(a["type"] == "handoff" for a in r.suggested_actions)
