"""Guest chat: rate limiting, then the chat engine (RAG answer or handoff flow), as JSON or SSE events."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from fastapi import HTTPException

from controllers.BaseController import BaseController
from core.ratelimit import RateLimiter
from models.enums.ResponseEnums import ResponseSignal
from models.TenantModel import Tenant
from routes.schemas.chat import ChatIn
from services.chat_service import ChatEngine, ChatRequest

log = logging.getLogger(__name__)


def sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


class NLPController(BaseController):
    @property
    def engine(self) -> ChatEngine:
        return self.state.engine

    def check_rate_limit(self, client_ip: str, session_id: str | None) -> None:
        limiter: RateLimiter = self.state.rate_limiter
        keys = [f"ip:{client_ip}"] + ([f"s:{session_id}"] if session_id else [])
        retry = limiter.hit(*keys)
        if retry is not None:
            raise HTTPException(
                status_code=429,
                detail=ResponseSignal.TOO_MANY_MESSAGES.value,
                headers={"Retry-After": str(int(retry) + 1)},
            )

    @staticmethod
    def build_request(t: Tenant, body: ChatIn) -> ChatRequest:
        if not body.message.strip() and not body.action:
            raise HTTPException(status_code=422, detail=ResponseSignal.MESSAGE_REQUIRED.value)
        return ChatRequest(
            tenant=t, message=body.message, session_id=body.session_id, ui_language=body.language, action=body.action
        )

    async def answer(self, req: ChatRequest) -> dict[str, Any]:
        return (await self.engine.complete(req)).to_dict()

    async def stream_events(self, req: ChatRequest) -> AsyncIterator[str]:
        """SSE: `token` deltas, then one `done` with the full result (or `error`)."""
        try:
            async for kind, payload in self.engine.run(req):
                if kind == "token":
                    yield sse("token", {"t": payload})
                else:
                    yield sse("done", payload.to_dict())
        except Exception:  # pragma: no cover - surfaced to the client, details stay in logs
            log.exception("chat stream failed")
            yield sse("error", {"detail": "internal error"})
