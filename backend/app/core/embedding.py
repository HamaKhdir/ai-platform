import hashlib
from typing import Protocol

import httpx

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


class OpenAIEmbedder:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        model: str = "text-embedding-3-small",
        transport: "httpx.AsyncBaseTransport | None" = None,
        retries: int = 2,
    ):
        self.model_name = model
        self._key = api_key
        self._url = base_url.rstrip("/") + "/embeddings"
        self._transport = transport
        self._retries = retries

    async def embed(self, texts: list[str]) -> list[list[float]]:
        body = {"model": self.model_name, "input": texts}
        headers = {"Authorization": f"Bearer {self._key}"}
        last = "unknown"
        async with httpx.AsyncClient(transport=self._transport, timeout=30.0) as client:
            for _ in range(self._retries + 1):
                try:
                    r = await client.post(self._url, json=body, headers=headers)
                except httpx.HTTPError as exc:
                    last = type(exc).__name__
                    continue
                if r.status_code == 429 or r.status_code >= 500:
                    last = f"http {r.status_code}"
                    continue
                if r.status_code != 200:
                    raise EmbeddingError(f"provider returned http {r.status_code}")
                try:
                    items = sorted(r.json()["data"], key=lambda d: d["index"])
                    vectors = [d["embedding"] for d in items]
                except (ValueError, KeyError, TypeError):
                    raise EmbeddingError("provider returned an unreadable body") from None
                return check_vectors(texts, vectors)
        raise EmbeddingError(f"provider unavailable ({last})")
