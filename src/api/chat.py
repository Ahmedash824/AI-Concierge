from __future__ import annotations

import json
import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from api.deps import get_tenant
from core.ratelimit import RateLimiter
from models.enums.ResponseEnums import ResponseSignal
from models.TenantModel import Tenant
from services.chat_service import ChatEngine, ChatRequest

router = APIRouter(prefix="/api/v1", tags=["chat"])

_SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


class ChatIn(BaseModel):
    message: str = Field(default="", max_length=4000)
    session_id: str | None = None
    language: Literal["ar", "en"] | None = None  # UI language (used when the message is too short to tell)
    stream: bool = False
    action: str | None = Field(default=None, max_length=80)

    @field_validator("session_id")
    @classmethod
    def _session(cls, v: str | None) -> str | None:
        if v is not None and not _SESSION_RE.match(v):
            raise ValueError("invalid session_id")
        return v


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/{tenant}/chat")
async def chat(body: ChatIn, request: Request, t: Annotated[Tenant, Depends(get_tenant)]):
    if not body.message.strip() and not body.action:
        raise HTTPException(status_code=422, detail=ResponseSignal.MESSAGE_REQUIRED.value)
    limiter: RateLimiter = request.app.state.rate_limiter
    keys = [f"ip:{_client_ip(request)}"] + ([f"s:{body.session_id}"] if body.session_id else [])
    retry = limiter.hit(*keys)
    if retry is not None:
        raise HTTPException(
            status_code=429, detail=ResponseSignal.TOO_MANY_MESSAGES.value, headers={"Retry-After": str(int(retry) + 1)}
        )

    engine: ChatEngine = request.app.state.engine
    req = ChatRequest(
        tenant=t, message=body.message, session_id=body.session_id, ui_language=body.language, action=body.action
    )
    if not body.stream:
        return (await engine.complete(req)).to_dict()

    async def events():
        try:
            async for kind, payload in engine.run(req):
                if kind == "token":
                    yield _sse("token", {"t": payload})
                else:
                    yield _sse("done", payload.to_dict())
        except Exception:  # pragma: no cover - surfaced to the client, details stay in logs
            request.app.state.logger.exception("chat stream failed")
            yield _sse("error", {"detail": "internal error"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
