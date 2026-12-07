"""In-memory sliding-window rate limiter (single worker). Swap for Redis if you scale out."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float = 60.0, max_keys: int = 50_000) -> None:
        self.limit = limit
        self.window = window_seconds
        self.max_keys = max_keys
        self._hits: defaultdict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, *keys: str) -> float | None:
        """Record a hit for every key; return seconds to wait if any key is over the limit, else None."""
        if self.limit <= 0:
            return None
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > self.max_keys:
                self._hits.clear()
            retry = None
            for key in keys:
                q = self._hits[key]
                while q and now - q[0] > self.window:
                    q.popleft()
                if len(q) >= self.limit:
                    retry = max(retry or 0.0, self.window - (now - q[0]))
            if retry is None:
                for key in keys:
                    self._hits[key].append(now)
            return retry
