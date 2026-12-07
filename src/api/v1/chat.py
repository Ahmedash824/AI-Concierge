from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from api.v1.deps import GuestTenant, client_ip, nlp_controller
from controllers.NLPController import NLPController
from routes.schemas.chat import ChatIn

router = APIRouter(prefix="/api/v1", tags=["chat"])


@router.post("/{tenant}/chat")
async def chat(body: ChatIn, request: Request, t: GuestTenant, nlp: Annotated[NLPController, Depends(nlp_controller)]):
    req = nlp.build_request(t, body)
    nlp.check_rate_limit(client_ip(request), body.session_id)
    if not body.stream:
        return await nlp.answer(req)
    return StreamingResponse(
        nlp.stream_events(req),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
