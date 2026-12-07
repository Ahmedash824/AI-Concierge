from enum import Enum


class LLMEnums(Enum):
    """Values of LLM_PROVIDER."""

    GEMINI = "gemini"
    GROQ = "groq"
    EXTRACTIVE = "extractive"  # offline demo: best retrieved passage, no API key
    FAKE = "fake"  # deterministic, for tests


class RoleEnums(Enum):
    USER = "user"
    ASSISTANT = "assistant"


class GeminiEnums(Enum):
    USER = "user"
    ASSISTANT = "model"


class OpenAIEnums(Enum):
    """Chat roles for OpenAI-compatible APIs (Groq)."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
