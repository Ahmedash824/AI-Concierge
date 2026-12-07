"""Google Gemini provider (default) using the `google-genai` SDK."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Any

from stores.llm.LLMEnums import GeminiEnums, RoleEnums
from stores.llm.LLMInterface import Completion, LLMError, LLMInterface, Message, StreamChunk, Usage


def _usage(meta: Any) -> Usage:
    if meta is None:
        return Usage()
    return Usage(
        input_tokens=getattr(meta, "prompt_token_count", 0) or 0,
        output_tokens=getattr(meta, "candidates_token_count", 0) or 0,
    )


class GeminiProvider(LLMInterface):
    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        thinking_level: str | None = None,
        thinking_budget: int | None = None,
    ) -> None:
        if not api_key:
            raise LLMError("GEMINI_API_KEY is not set")
        from google import genai

        self.model = model
        self._client = genai.Client(api_key=api_key)
        self._thinking_level = thinking_level
        self._thinking_budget = thinking_budget

    def _contents(self, messages: Sequence[Message]) -> list[Any]:
        from google.genai import types

        return [
            types.Content(
                role=GeminiEnums.USER.value if m.role == RoleEnums.USER.value else GeminiEnums.ASSISTANT.value,
                parts=[types.Part.from_text(text=m.content)],
            )
            for m in messages
        ]

    def _config(self, system: str | None, temperature: float, max_tokens: int, json_mode: bool) -> Any:
        from google.genai import types

        thinking = None
        if self._thinking_level or self._thinking_budget is not None:
            thinking = types.ThinkingConfig(thinking_level=self._thinking_level, thinking_budget=self._thinking_budget)
        return types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            max_output_tokens=max_tokens,
            response_mime_type="application/json" if json_mode else None,
            thinking_config=thinking,
        )

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 700,
        json_mode: bool = False,
    ) -> Completion:
        try:
            resp = await self._client.aio.models.generate_content(
                model=self.model,
                contents=self._contents(messages),
                config=self._config(system, temperature, max_tokens, json_mode),
            )
        except Exception as exc:  # SDK raises many error types; normalise them
            raise LLMError(f"Gemini request failed: {exc}") from exc
        return Completion(text=resp.text or "", model=self.model, usage=_usage(resp.usage_metadata))

    async def stream(
        self,
        messages: Sequence[Message],
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 700,
    ) -> AsyncIterator[StreamChunk]:
        try:
            response = await self._client.aio.models.generate_content_stream(
                model=self.model,
                contents=self._contents(messages),
                config=self._config(system, temperature, max_tokens, False),
            )
            last_meta = None
            async for chunk in response:
                if chunk.usage_metadata is not None:
                    last_meta = chunk.usage_metadata
                if chunk.text:
                    yield StreamChunk(text=chunk.text)
        except Exception as exc:
            raise LLMError(f"Gemini stream failed: {exc}") from exc
        yield StreamChunk(usage=_usage(last_meta))
