"""Deterministic offline provider for tests, CI and key-less local demos."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Sequence

from stores.llm.LLMInterface import Completion, LLMInterface, Message, StreamChunk, Usage

Responder = Callable[[Sequence[Message], str | None], str]


def _echo(messages: Sequence[Message], system: str | None) -> str:
    last = messages[-1].content if messages else ""
    return f"[fake-llm] {last}"


class FakeProvider(LLMInterface):
    name = "fake"

    def __init__(self, responder: Responder | None = None, model: str = "fake-1") -> None:
        self.model = model
        self.responder = responder or _echo
        self.calls: list[tuple[list[Message], str | None]] = []

    def _answer(self, messages: Sequence[Message], system: str | None) -> tuple[str, Usage]:
        self.calls.append((list(messages), system))
        text = self.responder(messages, system)
        usage = Usage(
            input_tokens=sum(len(m.content.split()) for m in messages) + len((system or "").split()),
            output_tokens=len(text.split()),
        )
        return text, usage

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 700,
        json_mode: bool = False,
    ) -> Completion:
        text, usage = self._answer(messages, system)
        return Completion(text=text, model=self.model, usage=usage)

    async def stream(
        self,
        messages: Sequence[Message],
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 700,
    ) -> AsyncIterator[StreamChunk]:
        text, usage = self._answer(messages, system)
        for word in text.split(" "):
            yield StreamChunk(text=word + " ")
        yield StreamChunk(usage=usage)
