import pytest
from sqlalchemy import text

from app.core.embedding import FakeEmbedder
from app.models import Document, Tenant
from app.services.ingest import embed_pieces, store_chunks


class CountingEmbedder(FakeEmbedder):
    calls = 0

    async def embed(self, texts):
        type(self).calls += 1
        return await super().embed(texts)


async def test_empty_text_raises_before_any_embedding_call():
    CountingEmbedder.calls = 0
    with pytest.raises(ValueError):
        await embed_pieces("   \n", CountingEmbedder())
    assert CountingEmbedder.calls == 0


async def test_store_chunks_writes_one_row_per_piece_in_order(db_session):
    t = Tenant(name="One", slug="one")
    db_session.add(t)
    await db_session.flush()
    d = Document(tenant_id=t.id, title="D")
    db_session.add(d)
    await db_session.flush()
    pieces, vectors = await embed_pieces("alpha beta gamma", FakeEmbedder())
    await store_chunks(db_session, t.id, d.id, pieces, vectors, "fake-1536")
    rows = (await db_session.execute(
        text("SELECT position, content FROM chunks WHERE document_id = :d ORDER BY position"),
        {"d": str(d.id)},
    )).all()
    assert [r.position for r in rows] == list(range(len(pieces)))
    assert [r.content for r in rows] == pieces
