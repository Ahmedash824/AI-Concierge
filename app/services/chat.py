"""UI-agnostic chat engine. Web chat, widget, and future voice/avatar front ends all call `ChatEngine.run`.

`run` yields ("token", str) events while the answer streams, then one ("done", ChatResult).
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass, field
from typing import Any

from app.core.config import Settings
from app.db.base import Database
from app.db.models import ChatTurn
from app.llm.base import LLMError, LLMProvider, Message, Usage
from app.rag.manager import IndexManager, IndexNotReady
from app.rag.text import detect_language, tokenize
from app.rag.types import RetrievedChunk
from app.services.fields import SENSITIVE_REPLY, contains_sensitive, mask_sensitive
from app.services.handoff import Action, FlowReply, HandoffFlow
from app.services.memory import SessionState, SessionStore
from app.services.prompting import context_block, system_prompt, user_turn
from app.services.stream_filter import StreamFilter, strip_citations
from app.tenants.loader import Tenant

log = logging.getLogger(__name__)

_LETTERS = re.compile(r"[^\W\d_]", re.UNICODE)

TEXT = {
    "talk_to_staff": {"en": "Talk to our team", "ar": "التحدث مع الفريق"},
    "error": {
        "en": "Sorry, I'm having a little trouble right now. Would you like me to connect you with our team?",
        "ar": "عذراً، أواجه مشكلة بسيطة الآن. هل تريد أن أوصلك بفريقنا؟",
    },
}


def _tx(key: str, lang: str) -> str:
    return TEXT[key].get(lang, TEXT[key]["en"])


@dataclass
class ChatRequest:
    tenant: Tenant
    message: str
    session_id: str | None = None
    ui_language: str | None = None
    action: str | None = None  # e.g. "handoff" or "handoff:spa" from a quick-reply chip


@dataclass
class ChatResult:
    session_id: str
    turn_id: str
    answer: str
    language: str
    answered: bool
    sources: list[dict[str, Any]] = field(default_factory=list)
    suggested_actions: list[dict[str, str]] = field(default_factory=list)
    handoff: dict[str, Any] | None = None
    catalog_items: list[str] = field(default_factory=list)
    latency_ms: float = 0.0
    first_token_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def resolve_language(message: str, state: SessionState, ui_language: str | None) -> str:
    """Language of the reply: the message's language, unless it's too short to tell."""
    if len(_LETTERS.findall(message)) < 4:
        return state.language or ui_language or detect_language(message)
    return detect_language(message)


class ChatEngine:
    def __init__(
        self,
        llm: LLMProvider,
        indexes: IndexManager,
        sessions: SessionStore,
        handoff: HandoffFlow,
        db: Database,
        settings: Settings,
    ) -> None:
        self.llm = llm
        self.indexes = indexes
        self.sessions = sessions
        self.handoff = handoff
        self.db = db
        self.settings = settings

    # --- retrieval -----------------------------------------------------------------------------------
    def _retrieve(self, tenant_id: str, query: str) -> list[RetrievedChunk]:
        try:
            return self.indexes.retriever(tenant_id).search(query)
        except IndexNotReady as exc:
            log.warning("%s", exc)
            return []

    @staticmethod
    def _retrieval_query(message: str, state: SessionState) -> str:
        """Short follow-ups ("and for kids?") are expanded with the previous guest message."""
        if len(tokenize(message)) <= 3:
            previous = [m.content for m in state.history if m.role == "user"]
            if previous:
                return f"{previous[-1]} {message}"
        return message

    # --- main entry ----------------------------------------------------------------------------------
    async def run(self, req: ChatRequest) -> AsyncIterator[tuple[str, Any]]:
        started = time.perf_counter()
        tenant = req.tenant
        session_id = req.session_id or uuid.uuid4().hex
        state = self.sessions.get(tenant.id, session_id)
        message = req.message.strip()[: self.settings.max_message_chars]
        lang = resolve_language(message, state, req.ui_language) if message else (req.ui_language or "en")
        state.language = lang if lang in ("ar", "en") else state.language
        ui_lang = lang if lang in ("ar", "en") else (state.language or tenant.config.default_language)

        result = ChatResult(session_id=session_id, turn_id=uuid.uuid4().hex, answer="", language=lang, answered=True)
        first_token: list[float] = []
        usage = Usage()
        hits: list[RetrievedChunk] = []

        def emit_time() -> None:
            if not first_token:
                first_token.append((time.perf_counter() - started) * 1000)

        flow_reply: FlowReply | None = None
        safe_message = mask_sensitive(message)

        if req.action and req.action.startswith("handoff"):
            dept = req.action.partition(":")[2] or None
            # a "Request" button on a catalog card sends the item as the message: keep it as the subject
            subject = message if dept and message else None
            flow_reply = self.handoff.start(state, tenant, dept, ui_lang, subject=subject)
        elif self.handoff.active(state):
            flow_reply = await self.handoff.step(state, tenant, message, ui_lang, session_id)
        elif contains_sensitive(message):
            flow_reply = FlowReply(SENSITIVE_REPLY.get(ui_lang, SENSITIVE_REPLY["en"]), handoff=None)

        if flow_reply is not None and not flow_reply.is_question:
            emit_time()
            yield "token", flow_reply.text
            result.answer = flow_reply.text
            result.handoff = flow_reply.handoff
            result.suggested_actions = [a.to_dict() for a in flow_reply.actions]
        else:
            # ---- grounded RAG answer -------------------------------------------------------------------
            hits = await asyncio.to_thread(self._retrieve, tenant.id, self._retrieval_query(message, state))
            context, id_map = context_block(hits)
            messages = [*state.history, Message("user", user_turn(message, context))]
            filt = StreamFilter()
            try:
                async for chunk in self.llm.stream(
                    messages,
                    system=system_prompt(tenant, lang),
                    temperature=self.settings.llm_temperature,
                    max_tokens=self.settings.llm_max_tokens,
                ):
                    if chunk.usage:
                        usage = chunk.usage
                    if chunk.text:
                        visible = filt.feed(chunk.text)
                        if visible:
                            emit_time()
                            result.answer += visible
                            yield "token", visible
                final = filt.finish()
                if final.visible:
                    emit_time()
                    result.answer += final.visible
                    yield "token", final.visible
                meta = final.meta
            except LLMError as exc:
                log.error("LLM failure for %s: %s", tenant.id, exc)
                text = _tx("error", ui_lang)
                emit_time()
                yield "token", text
                result.answer = text
                meta = {"answered": False, "handoff": None, "suggestions": []}
                final = None

            result.answer = result.answer.strip()
            result.answered = bool(meta.get("answered", True))
            cited = [c for c in (final.cited if final else []) if c in id_map]
            result.sources = [
                {
                    "id": h.chunk.id,
                    "source": h.chunk.source,
                    "section": h.chunk.section,
                    "page": h.chunk.page,
                    "cited": cid in cited,
                    "score": round(h.score, 5),
                }
                for cid, h in id_map.items()
            ]
            relevant = [id_map[c] for c in cited] or hits[:2]
            result.catalog_items = list(
                dict.fromkeys(h.chunk.metadata["catalog_item"] for h in relevant if "catalog_item" in h.chunk.metadata)
            )[:3]
            actions = [Action(str(s)[:60]) for s in (meta.get("suggestions") or [])[:3] if str(s).strip()]

            if flow_reply is not None:  # a question asked in the middle of a request: answer, then remind
                reminder = "\n\n" + flow_reply.text
                yield "token", reminder
                result.answer += reminder
                result.handoff = flow_reply.handoff
                actions = flow_reply.actions
            else:
                dept_id = meta.get("handoff")
                if isinstance(dept_id, str) and tenant.config.department(dept_id):
                    # the model already announced the handoff, so skip the flow's intro and ask right away
                    started_flow = self.handoff.start(state, tenant, dept_id, ui_lang, intro=False)
                    if started_flow:
                        addition = "\n\n" + started_flow.text
                        yield "token", addition
                        result.answer += addition
                        result.handoff = started_flow.handoff
                        actions = started_flow.actions
                if not result.answered and result.handoff is None:
                    actions.append(Action(_tx("talk_to_staff", ui_lang), "handoff", "handoff"))
            result.suggested_actions = [a.to_dict() for a in actions]

        result.latency_ms = round((time.perf_counter() - started) * 1000, 1)
        result.first_token_ms = round(first_token[0], 1) if first_token else None
        self.sessions.add_turn(state, safe_message, strip_citations(result.answer))
        await asyncio.to_thread(self._log_turn, tenant.id, safe_message, result, hits, usage)
        yield "done", result

    def _log_turn(
        self, tenant_id: str, question: str, result: ChatResult, hits: list[RetrievedChunk], usage: Usage
    ) -> None:
        try:
            with self.db.session_factory() as db:
                db.add(
                    ChatTurn(
                        id=result.turn_id,
                        tenant_id=tenant_id,
                        session_id=result.session_id,
                        language=result.language,
                        question=question,
                        answer=result.answer,
                        retrieved_chunk_ids=[h.chunk.id for h in hits],
                        answered=result.answered,
                        latency_ms=result.latency_ms,
                        first_token_ms=result.first_token_ms,
                        input_tokens=usage.input_tokens or None,
                        output_tokens=usage.output_tokens or None,
                        model=getattr(self.llm, "model", None),
                        handoff_department=(result.handoff or {}).get("department", {}).get("id")
                        if result.handoff
                        else None,
                    )
                )
                db.commit()
        except Exception:  # logging must never break the chat
            log.exception("failed to log chat turn")

    async def complete(self, req: ChatRequest) -> ChatResult:
        result: ChatResult | None = None
        async for kind, payload in self.run(req):
            if kind == "done":
                result = payload
        assert result is not None
        return result
