import hashlib
from typing import Protocol

EMBEDDING_DIM = 1536


class EmbeddingError(Exception):
    """Provider failed or returned something unusable: callers must not store it."""


class Embedder(Protocol):
    model_name: str

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


def check_vectors(texts: list[str], vectors: list[list[float]]) -> list[list[float]]:
    if len(vectors) != len(texts):
        raise EmbeddingError("provider returned a different number of vectors")
    for v in vectors:
        if len(v) != EMBEDDING_DIM:
            raise EmbeddingError(f"unexpected embedding dimension {len(v)}")
    return vectors


class FakeEmbedder:
    """Deterministic, offline: used by tests so no customer text leaves the machine."""

    model_name = "fake-1536"

    async def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            d = hashlib.sha256(t.encode()).digest()
            out.append([d[i % len(d)] / 255.0 for i in range(EMBEDDING_DIM)])
        return check_vectors(texts, out)
