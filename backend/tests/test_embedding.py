import pytest

from app.core.embedding import EMBEDDING_DIM, EmbeddingError, FakeEmbedder, check_vectors


async def test_fake_is_deterministic():
    e = FakeEmbedder()
    a = await e.embed(["hello"])
    b = await e.embed(["hello"])
    assert a == b


async def test_fake_dimension_is_1536():
    vs = await FakeEmbedder().embed(["a", "b"])
    assert len(vs) == 2
    assert all(len(v) == EMBEDDING_DIM == 1536 for v in vs)


def test_check_vectors_rejects_wrong_count():
    with pytest.raises(EmbeddingError):
        check_vectors(["a", "b"], [[0.0] * EMBEDDING_DIM])


def test_check_vectors_rejects_wrong_dim():
    with pytest.raises(EmbeddingError):
        check_vectors(["a"], [[0.0] * 10])


async def test_fake_different_texts_differ():
    a, b = await FakeEmbedder().embed(["alpha", "beta"])
    assert a != b
