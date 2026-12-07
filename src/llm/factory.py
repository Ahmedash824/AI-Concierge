from __future__ import annotations

from core.config import Settings
from llm.base import LLMError, LLMProvider


def create_llm(settings: Settings) -> LLMProvider:
    """Build the LLM provider selected by `LLM_PROVIDER`."""
    provider = settings.LLM_PROVIDER
    if provider == "gemini":
        from llm.gemini import GeminiProvider

        return GeminiProvider(
            settings.GEMINI_API_KEY or "",
            settings.GEMINI_MODEL,
            thinking_level=settings.GEMINI_THINKING_LEVEL,
            thinking_budget=settings.GEMINI_THINKING_BUDGET,
        )
    if provider == "groq":
        from llm.groq import GroqProvider

        return GroqProvider(settings.GROQ_API_KEY or "", settings.GROQ_MODEL)
    if provider == "extractive":
        from llm.extractive import ExtractiveLLM

        return ExtractiveLLM()
    if provider == "fake":
        from llm.fake import FakeLLM

        return FakeLLM()
    raise LLMError(f"unknown LLM provider {provider!r}")
