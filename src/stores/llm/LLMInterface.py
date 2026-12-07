"""Provider-neutral LLM contract. The chat engine only ever talks to `LLMInterface`."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Literal


class LLMError(RuntimeError):
    """Raised when a provider call fails or the provider is misconfigured."""


@dataclass(frozen=True)
class Message:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True)
class Completion:
    text: str
    model: str
    usage: Usage


@dataclass(frozen=True)
class StreamChunk:
    """One streaming event: a text delta, and/or final usage on the last chunk."""

    text: str = ""
    usage: Usage | None = None


class LLMInterface(ABC):
    name: str
    model: str

    @abstractmethod
    async def complete(
        self,
        messages: Sequence[Message],
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 700,
        json_mode: bool = False,
    ) -> Completion:
        """Return the full completion for a conversation."""

    @abstractmethod
    def stream(
        self,
        messages: Sequence[Message],
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 700,
    ) -> AsyncIterator[StreamChunk]:
        """Yield text deltas as they arrive; the final chunk may carry usage."""
