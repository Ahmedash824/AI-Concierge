from enum import Enum


class EmbeddingEnums(Enum):
    """Values of EMBEDDING_PROVIDER."""

    GEMINI = "gemini"
    LOCAL = "local"  # multilingual-e5 via sentence-transformers (requirements-local.txt)
    FAKE = "fake"  # hashing embedder, for tests and offline demos


class DocumentTypeEnum(Enum):
    DOCUMENT = "document"
    QUERY = "query"


class GeminiTaskEnums(Enum):
    DOCUMENT = "RETRIEVAL_DOCUMENT"
    QUERY = "RETRIEVAL_QUERY"


class E5PrefixEnums(Enum):
    DOCUMENT = "passage: "
    QUERY = "query: "
