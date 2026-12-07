"""Creates the answer provider selected by LLM_PROVIDER (gemini | groq | extractive | fake).

Switching providers is a .env change only; provider SDKs are imported lazily.
"""

from __future__ import annotations

from core.config import Settings
from stores.llm.LLMEnums import LLMEnums
from stores.llm.LLMInterface import LLMError, LLMInterface


class LLMProviderFactory:
    def __init__(self, config: Settings) -> None:
        self.config = config

    def create(self, provider: str | None = None) -> LLMInterface:
        cfg = self.config
        try:
            kind = LLMEnums(provider or cfg.LLM_PROVIDER)
        except ValueError:
            raise LLMError(f"unknown LLM provider {provider or cfg.LLM_PROVIDER!r}") from None

        if kind == LLMEnums.GEMINI:
            from stores.llm.providers.GeminiProvider import GeminiProvider

            return GeminiProvider(
                cfg.GEMINI_API_KEY or "",
                cfg.GEMINI_MODEL,
                thinking_level=cfg.GEMINI_THINKING_LEVEL,
                thinking_budget=cfg.GEMINI_THINKING_BUDGET,
            )
        if kind == LLMEnums.GROQ:
            from stores.llm.providers.GroqProvider import GroqProvider

            return GroqProvider(cfg.GROQ_API_KEY or "", cfg.GROQ_MODEL)
        if kind == LLMEnums.EXTRACTIVE:
            from stores.llm.providers.ExtractiveProvider import ExtractiveProvider

            return ExtractiveProvider()
        from stores.llm.providers.FakeProvider import FakeProvider

        return FakeProvider()
