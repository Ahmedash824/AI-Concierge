"""Key-less offline provider for demos: replies with the best-matching retrieved passage.

Not a language model — it cannot rephrase, translate or reason — but it exercises the whole stack
(retrieval, streaming, chips, handoff) without an API key. Select with LLM_PROVIDER=extractive.
"""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator, Sequence

from ingestion.normalize import detect_language, tokenize
from stores.llm.LLMInterface import Completion, LLMInterface, Message, StreamChunk, Usage

_DOC = re.compile(r'<doc id="(c\d+)" title="([^"]*)">\n(.*?)\n</doc>', re.S)
_MSG = re.compile(r"<message>\n(.*?)\n</message>", re.S)
_DEPT = re.compile(r"^- ([a-z0-9-]+): .*?\(keywords: (.*?)\)$", re.M)
_BOOK = re.compile(r"\b(book|reserve|reservation|order|request|arrange)\b|احجز|حجز|اطلب|عايز احجز|أريد حجز", re.I)

_NO_INFO = {
    "en": "I'm sorry, I don't have that information. Would you like me to connect you with our team?",
    "ar": "عذراً، لا تتوفر لدي هذه المعلومة. هل تريد أن أوصلك بفريقنا؟",
}
_HANDOFF = {"en": "I'd be happy to arrange that for you.", "ar": "يسعدني ترتيب ذلك لك."}


def _sentences(text: str, limit: int = 320) -> str:
    text = re.sub(r"(?m)^\s*[-•*]\s+", "", text)  # list markers
    text = re.sub(r"\s+", " ", text).strip(" ,")
    out = ""
    for sent in re.split(r"(?<=[.!?؟])\s+", text):
        if out and len(out) + len(sent) > limit:
            break
        out = f"{out} {sent}".strip()
    return out[:limit]


class ExtractiveProvider(LLMInterface):
    name = "extractive"
    model = "extractive-demo"

    def _respond(self, messages: Sequence[Message], system: str | None) -> str:
        last = messages[-1].content if messages else ""
        if system and system.startswith("You extract"):
            return json.dumps({"intent": "unknown", "fields": {}})
        m = _MSG.search(last)
        question = m.group(1) if m else last
        lang = "ar" if detect_language(question) == "ar" else "en"
        meta: dict = {"answered": True, "handoff": None, "suggestions": []}

        if _BOOK.search(question):
            q_tokens = set(tokenize(question))
            best_dept, best = None, 0
            for dept_id, keywords in _DEPT.findall(system or ""):
                score = len(q_tokens & set(tokenize(keywords)))
                if score > best:
                    best_dept, best = dept_id, score
            if best_dept:
                meta["handoff"] = best_dept
                return _HANDOFF[lang] + "\n<<<META>>>" + json.dumps(meta)

        q = set(tokenize(question))
        scored = []
        for cid, title, body in _DOC.findall(last):
            doc_lang = "ar" if detect_language(body) == "ar" else "en"
            title_tokens = set(tokenize(title.split(">")[-1]))  # the most specific heading
            overlap = len(q & set(tokenize(body))) + 2 * len(q & title_tokens)
            scored.append((overlap + (0.5 if doc_lang == lang else 0), cid, body))
        scored.sort(reverse=True)
        if not scored or scored[0][0] < 1.5:
            meta["answered"] = False
            return _NO_INFO[lang] + "\n<<<META>>>" + json.dumps(meta)
        _, cid, body = scored[0]
        return f"{_sentences(body)} [{cid}]" + "\n<<<META>>>" + json.dumps(meta)

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 700,
        json_mode: bool = False,
    ) -> Completion:
        return Completion(text=self._respond(messages, system), model=self.model, usage=Usage())

    async def stream(
        self,
        messages: Sequence[Message],
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 700,
    ) -> AsyncIterator[StreamChunk]:
        text = self._respond(messages, system)
        for i in range(0, len(text), 12):
            yield StreamChunk(text=text[i : i + 12])
        yield StreamChunk(usage=Usage())
