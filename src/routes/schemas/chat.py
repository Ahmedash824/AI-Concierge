from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

_SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


class ChatIn(BaseModel):
    """Body of `POST /api/v1/{tenant}/chat`."""

    message: str = Field(default="", max_length=4000)
    session_id: str | None = None
    language: Literal["ar", "en"] | None = None  # UI language (used when the message is too short to tell)
    stream: bool = False  # true -> text/event-stream (token… then done)
    action: str | None = Field(default=None, max_length=80)  # a suggestion/button the guest tapped

    @field_validator("session_id")
    @classmethod
    def _session(cls, v: str | None) -> str | None:
        if v is not None and not _SESSION_RE.match(v):
            raise ValueError("invalid session_id")
        return v
