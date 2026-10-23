import httpx
import pytest

from app.core.embedding import EMBEDDING_DIM, EmbeddingError, OpenAIEmbedder

KEY = "sk-test-secret-key"


def vec(x: float) -> list[float]:
    return [x] * EMBEDDING_DIM


def make(handler, retries=2):
    return OpenAIEmbedder(KEY, transport=httpx.MockTransport(handler), retries=retries)


def ok(vectors_by_index):
    data = [{"index": i, "embedding": v} for i, v in vectors_by_index]
    return httpx.Response(200, json={"data": data})


async def test_success_sorts_by_index():
    emb = make(lambda r: ok([(1, vec(0.2)), (0, vec(0.1))]))
    out = await emb.embed(["a", "b"])
    assert out[0][0] == 0.1 and out[1][0] == 0.2


async def test_retries_429_then_succeeds():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429)
        return ok([(0, vec(0.5))])

    out = await make(handler).embed(["a"])
    assert out[0][0] == 0.5 and len(calls) == 2


async def test_persistent_500_raises():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(500)

    with pytest.raises(EmbeddingError):
        await make(handler).embed(["a"])
    assert len(calls) == 3


async def test_401_fails_immediately():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(401)

    with pytest.raises(EmbeddingError) as e:
        await make(handler).embed(["a"])
    assert len(calls) == 1
    assert "http 401" in str(e.value)


async def test_error_message_never_contains_key():
    with pytest.raises(EmbeddingError) as e:
        await make(lambda r: httpx.Response(401, text=KEY)).embed(["secret text"])
    assert KEY not in str(e.value)
    assert "secret text" not in str(e.value)


async def test_wrong_dimension_raises():
    with pytest.raises(EmbeddingError):
        await make(lambda r: ok([(0, [0.0] * 10)])).embed(["a"])


async def test_sends_bearer_and_model():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers["authorization"]
        seen["body"] = request.read()
        return ok([(0, vec(0.1))])

    await make(handler).embed(["a"])
    assert seen["auth"] == f"Bearer {KEY}"
    assert b"text-embedding-3-small" in seen["body"]
