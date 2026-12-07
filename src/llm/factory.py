from __future__ import annotations

from core.config import Settings
from llm.base import LLMError, LLMProvider


def create_llm(settings: Settings) -> LLMProvider:
    """Build the LLM provider selected by `LLM_PROVIDER`."""
    provider = settings.llm_provider
    if provider == "gemini":
        from llm.gemini import GeminiProvider

        return GeminiProvider(
            settings.gemini_api_key or "",
            settings.gemini_model,
            thinking_level=settings.gemini_thinking_level,
            thinking_budget=settings.gemini_thinking_budget,
        )
    if provider == "groq":
        from llm.groq import GroqProvider

        return GroqProvider(settings.groq_api_key or "", settings.groq_model)
    if provider == "extractive":
        from llm.extractive import ExtractiveLLM

        return ExtractiveLLM()
    if provider == "fake":
        from llm.fake import FakeLLM

        return FakeLLM()
    raise LLMError(f"unknown LLM provider {provider!r}")
