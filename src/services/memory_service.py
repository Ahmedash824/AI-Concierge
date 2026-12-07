"""Bounded per-session conversation memory (in-process LRU with TTL).

Single-worker deployments (the target) keep everything here; the full transcript is also in the DB.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from typing import Any

from stores.llm.LLMInterface import Message


@dataclass
class SessionState:
    history: deque[Message]
    language: str | None = None
    data: dict[str, Any] = field(default_factory=dict)  # e.g. active handoff flow
    touched: float = field(default_factory=time.monotonic)


class SessionStore:
    def __init__(self, max_turns: int = 8, max_sessions: int = 5000, ttl_seconds: int = 6 * 3600) -> None:
        self.max_turns = max_turns
        self.max_sessions = max_sessions
        self.ttl = ttl_seconds
        self._sessions: OrderedDict[str, SessionState] = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def key(tenant_id: str, session_id: str) -> str:
        return f"{tenant_id}:{session_id}"

    def get(self, tenant_id: str, session_id: str) -> SessionState:
        k = self.key(tenant_id, session_id)
        now = time.monotonic()
        with self._lock:
            state = self._sessions.get(k)
            if state is None or now - state.touched > self.ttl:
                state = SessionState(history=deque(maxlen=self.max_turns * 2))
                self._sessions[k] = state
            state.touched = now
            self._sessions.move_to_end(k)
            while len(self._sessions) > self.max_sessions:
                self._sessions.popitem(last=False)
            return state

    def add_turn(self, state: SessionState, user: str, assistant: str) -> None:
        with self._lock:
            state.history.append(Message("user", user))
            state.history.append(Message("assistant", assistant))

    def __len__(self) -> int:
        return len(self._sessions)
