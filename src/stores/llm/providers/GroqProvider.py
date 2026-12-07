"""Groq provider (OpenAI-compatible chat completions)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Any

from stores.llm.LLMInterface import Completion, LLMError, LLMInterface, Message, StreamChunk, Usage


def _usage(raw: Any) -> Usage | None:
    if raw is None:
        return None
    return Usage(
        input_tokens=getattr(raw, "prompt_tokens", 0) or 0,
        output_tokens=getattr(raw, "completion_tokens", 0) or 0,
    )


class GroqProvider(LLMInterface):
    name = "groq"

    def __init__(self, api_key: str, model: str) -> None:
        if not api_key:
            raise LLMError("GROQ_API_KEY is not set")
        from groq import AsyncGroq

        self.model = model
        self._client = AsyncGroq(api_key=api_key)

    @staticmethod
    def _messages(messages: Sequence[Message], system: str | None) -> list[dict[str, str]]:
        out = [{"role": "system", "content": system}] if system else []
        out.extend({"role": m.role, "content": m.content} for m in messages)
        return out

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 700,
        json_mode: bool = False,
    ) -> Completion:
        kwargs: dict[str, Any] = {}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = await self._client.chat.completions.create(
                model=self.model,
                messages=self._messages(messages, system),
                temperature=temperature,
                max_completion_tokens=max_tokens,
                **kwargs,
            )
        except Exception as exc:
            raise LLMError(f"Groq request failed: {exc}") from exc
        return Completion(
            text=resp.choices[0].message.content or "",
            model=self.model,
            usage=_usage(resp.usage) or Usage(),
        )

    async def stream(
        self,
        messages: Sequence[Message],
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 700,
    ) -> AsyncIterator[StreamChunk]:
        usage: Usage | None = None
        try:
            response = await self._client.chat.completions.create(
                model=self.model,
                messages=self._messages(messages, system),
                temperature=temperature,
                max_completion_tokens=max_tokens,
                stream=True,
            )
            async for chunk in response:
                # Groq reports usage on the final chunk under `x_groq.usage`.
                x_groq = getattr(chunk, "x_groq", None)
                usage = _usage(getattr(x_groq, "usage", None)) or _usage(getattr(chunk, "usage", None)) or usage
                if chunk.choices and chunk.choices[0].delta.content:
                    yield StreamChunk(text=chunk.choices[0].delta.content)
        except Exception as exc:
            raise LLMError(f"Groq stream failed: {exc}") from exc
        yield StreamChunk(usage=usage or Usage())
