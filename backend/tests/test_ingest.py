import pytest
from sqlalchemy import text

from app.core.embedding import EmbeddingError, FakeEmbedder
from app.models import Tenant
from app.services.ingest import ingest_document

TEXT = " ".join(f"Sentence number {i} is here." for i in range(80))


class FailingEmbedder:
    model_name = "failing"

    async def embed(self, texts):
        raise EmbeddingError("provider down")


async def _tenants(s):
    t1, t2 = Tenant(name="One", slug="one"), Tenant(name="Two", slug="two")
    s.add_all([t1, t2])
    await s.flush()
    return t1, t2


async def _runtime(s, tenant_id):
    await s.execute(text("SET LOCAL ROLE app_runtime"))
    q = text("SELECT set_config('app.current_tenant', :t, true)")
    await s.execute(q, {"t": str(tenant_id)})


async def _count(s, table):
    return (await s.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()


async def test_ingest_writes_document_and_chunks(db_session):
    t1, _ = await _tenants(db_session)
    await _runtime(db_session, t1.id)
    doc_id = await ingest_document(db_session, t1.id, "d", TEXT, FakeEmbedder(), 60, 10)
    n = await _count(db_session, "chunks")
    assert n > 1
    q = text("SELECT min(position), max(position), count(DISTINCT embedding_model), "
             "min(embedding_model) FROM chunks WHERE document_id = :d")
    lo, hi, models, name = (await db_session.execute(q, {"d": doc_id})).one()
    assert (lo, hi, models, name) == (0, n - 1, 1, "fake-1536")
    await db_session.rollback()


async def test_embedding_failure_writes_nothing(db_session):
    t1, _ = await _tenants(db_session)
    await _runtime(db_session, t1.id)
    with pytest.raises(EmbeddingError):
        await ingest_document(db_session, t1.id, "d", TEXT, FailingEmbedder())
    assert await _count(db_session, "documents") == 0
    assert await _count(db_session, "chunks") == 0
    await db_session.rollback()


async def test_empty_text_raises(db_session):
    t1, _ = await _tenants(db_session)
    await _runtime(db_session, t1.id)
    with pytest.raises(ValueError):
        await ingest_document(db_session, t1.id, "d", "   ", FakeEmbedder())
    assert await _count(db_session, "documents") == 0
    await db_session.rollback()


async def test_other_tenant_cannot_see_ingested_chunks(db_session):
    t1, t2 = await _tenants(db_session)
    await _runtime(db_session, t1.id)
    await ingest_document(db_session, t1.id, "d", TEXT, FakeEmbedder(), 60, 10)
    q = text("SELECT set_config('app.current_tenant', :t, true)")
    await db_session.execute(q, {"t": str(t2.id)})
    assert await _count(db_session, "chunks") == 0
    assert await _count(db_session, "documents") == 0
    await db_session.rollback()


class CountingEmbedder:
    model_name = "counting"

    def __init__(self, fail_on_call=None):
        self.calls = []
        self.fail_on_call = fail_on_call

    async def embed(self, texts):
        self.calls.append(len(texts))
        if self.fail_on_call == len(self.calls):
            raise EmbeddingError("provider down")
        return await FakeEmbedder().embed(texts)


def _many(monkeypatch, n):
    from app.services import ingest

    monkeypatch.setattr(ingest, "split", lambda *a, **k: [f"piece {i}" for i in range(n)])


async def test_embeds_in_batches_of_100(db_session, monkeypatch):
    _many(monkeypatch, 250)
    t1, _ = await _tenants(db_session)
    await _runtime(db_session, t1.id)
    emb = CountingEmbedder()
    await ingest_document(db_session, t1.id, "d", "x", emb)
    assert emb.calls == [100, 100, 50]
    assert await _count(db_session, "chunks") == 250
    await db_session.rollback()


async def test_failure_in_later_batch_writes_nothing(db_session, monkeypatch):
    _many(monkeypatch, 250)
    t1, _ = await _tenants(db_session)
    await _runtime(db_session, t1.id)
    with pytest.raises(EmbeddingError):
        await ingest_document(db_session, t1.id, "d", "x", CountingEmbedder(fail_on_call=2))
    assert await _count(db_session, "documents") == 0
    assert await _count(db_session, "chunks") == 0
    await db_session.rollback()


async def test_vectors_stay_aligned_with_chunks(db_session, monkeypatch):
    _many(monkeypatch, 130)
    t1, _ = await _tenants(db_session)
    await _runtime(db_session, t1.id)
    await ingest_document(db_session, t1.id, "d", "x", CountingEmbedder())
    fake = FakeEmbedder()
    q = text("SELECT content, embedding::text FROM chunks ORDER BY position")
    rows = (await db_session.execute(q)).all()
    for content, emb_text in rows[::40]:
        want = (await fake.embed([content]))[0]
        got = [float(x) for x in emb_text.strip("[]").split(",")]
        assert abs(got[0] - want[0]) < 1e-5 and abs(got[-1] - want[-1]) < 1e-5
    await db_session.rollback()
