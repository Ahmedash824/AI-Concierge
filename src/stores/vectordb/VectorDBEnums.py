from enum import Enum


class VectorDBEnums(Enum):
    """Values of VECTOR_STORE."""

    AUTO = "auto"  # chroma when installed, else numpy
    CHROMA = "chroma"
    NUMPY = "numpy"


class DistanceMethodEnums(Enum):
    COSINE = "cosine"
