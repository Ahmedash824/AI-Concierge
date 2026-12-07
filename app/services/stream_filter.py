"""Incrementally hide citation markers and the META trailer from streamed LLM text.

Adapted from the reference project's citation validator: grouped/labelled ids such as
"[c1, c2]" or "[id: c3]" are recognised, ids not sent in the context are reported as invalid.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from app.services.prompting import META_MARKER

_CITATION = re.compile(r"\s?\[(?:(?:id|source)\s*[:=]\s*)?c\d+(?:\s*[,;،]\s*(?:(?:id|source)\s*[:=]\s*)?c\d+)*\]")
_ID = re.compile(r"c\d+")
_HOLD_MAX = 40


@dataclass
class FilterResult:
    visible: str
    raw: str
    meta: dict[str, Any]
    cited: list[str] = field(default_factory=list)


class StreamFilter:
    def __init__(self) -> None:
        self._raw = ""  # everything before the marker
        self._pending = ""  # text not yet emitted
        self._tail = ""  # text after the marker
        self._in_meta = False
        self.cited: list[str] = []

    def _record_citations(self, text: str) -> None:
        for m in _CITATION.finditer(text):
            for cid in _ID.findall(m.group(0)):
                if cid not in self.cited:
                    self.cited.append(cid)

    def _clean(self, text: str) -> str:
        self._record_citations(text)
        return _CITATION.sub("", text)

    def feed(self, delta: str) -> str:
        if self._in_meta:
            self._tail += delta
            return ""
        self._pending += delta
        idx = self._pending.find(META_MARKER)
        if idx != -1:
            before, self._tail = self._pending[:idx], self._pending[idx + len(META_MARKER) :]
            self._in_meta = True
            self._pending = ""
            self._raw += before
            return self._clean(before.rstrip())
        # hold back a possible partial marker / citation at the end of the buffer
        hold_from = len(self._pending)
        pos = self._pending.rfind("[")
        if pos != -1 and len(self._pending) - pos <= _HOLD_MAX and "]" not in self._pending[pos:]:
            hold_from = pos  # possible citation still being written
        for k in range(min(len(META_MARKER) - 1, len(self._pending)), 0, -1):
            if self._pending.endswith(META_MARKER[:k]):  # possible start of the META marker
                hold_from = min(hold_from, len(self._pending) - k)
                break
        # keep whitespace just before a held "[" (or at the very end) with it: it may belong to " [c1]"
        while hold_from > 0 and self._pending[hold_from - 1].isspace():
            hold_from -= 1
        emit, self._pending = self._pending[:hold_from], self._pending[hold_from:]
        self._raw += emit
        return self._clean(emit)

    def finish(self) -> FilterResult:
        rest = ""
        if not self._in_meta:
            self._raw += self._pending
            rest = self._clean(self._pending.rstrip())
            self._pending = ""
        return FilterResult(visible=rest, raw=self._raw, meta=parse_meta(self._tail), cited=list(self.cited))


def parse_meta(text: str) -> dict[str, Any]:
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return {}
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def strip_citations(text: str) -> str:
    return _CITATION.sub("", text)
