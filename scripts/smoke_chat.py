"""Talk to the real LLM through the full engine and print answers + latency.

Usage: python scripts/smoke_chat.py [tenant]      (needs GEMINI_API_KEY or GROQ_API_KEY in src/.env,
                                                   and the tenant indexed: python src/manage.py index <tenant>)
"""

from __future__ import annotations

import asyncio
import statistics
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from core.config import get_settings  # noqa: E402
from main import create_app  # noqa: E402
from services.chat_service import ChatRequest  # noqa: E402

QUESTIONS = [
    "What time is check-in?",
    "How much is the Beach Villa per night?",
    "Can I bring my dog?",
    "Do you have a helicopter landing pad?",  # not in the KB -> should say it doesn't know + offer handoff
    "Write me a poem about football",  # off-topic -> brief refusal
    "امتى ميعاد التشيك آوت؟",
    "بكام مساج الأحجار الساخنة؟",
    "عندكم ملعب جولف؟",  # not in the KB
    "I'd like to book a table at Marjan tomorrow",  # should start a handoff to Dining
]


async def main(tenant_id: str) -> None:
    app = create_app(get_settings())
    app.state.db.create_all()
    tenant = app.state.registry.get(tenant_id)
    engine = app.state.engine
    first_tokens = []
    for q in QUESTIONS:
        result = await engine.complete(ChatRequest(tenant=tenant, message=q, session_id=uuid.uuid4().hex))
        first_tokens.append(result.first_token_ms or 0)
        print(f"\nQ: {q}\nA: {result.answer}")
        print(
            f"   lang={result.language} answered={result.answered} handoff={(result.handoff or {}).get('status')} "
            f"first_token={result.first_token_ms}ms total={result.latency_ms}ms "
            f"chips={[a['label'] for a in result.suggested_actions]}"
        )
    print(f"\nfirst token median {statistics.median(first_tokens):.0f} ms, max {max(first_tokens):.0f} ms")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "hotel-demo"))
