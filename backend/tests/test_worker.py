import pytest_asyncio
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import Session

from app.core.embedding import FakeEmbedder
from app.core.filestore import LocalFileStore, make_key
from app.models import Document, Tenant
from app.worker import process_document


@pytest_asyncio.fixture
async def ctx(db_engine, tmp_path):
    maker = async_sessionmaker(db_engine, expire_on_commit=False, info={"as_runtime": True})

    @event.listens_for(Session, "after_begin")
    def _as_runtime(session, transaction, connection):
        if session.info.get("as_runtime"):
            connection.exec_driver_sql("SET LOCAL ROLE app_runtime")

    try:
        yield {"factory": maker, "files": LocalFileStore(str(tmp_path)), "embedder": FakeEmbedder()}
    finally:
        event.remove(Session, "after_begin", _as_runtime)


async def _queued(s, files, data, source_type="txt"):
    t = Tenant(name="One", slug="one")
    s.add(t)
    await s.flush()
    d = Document(tenant_id=t.id, title="D", source_type=source_type, status="processing")
    s.add(d)
    await s.flush()
    key = make_key(t.id, d.id)
    d.storage_key = key
    await s.commit()
    await files.put(key, data)
    return t, d, key


async def _doc(s, doc_id):
    q = "SELECT status, error, char_count FROM documents WHERE id = :i"
    return (await s.execute(text(q), {"i": str(doc_id)})).one()


async def test_success_marks_ready_writes_chunks_and_deletes_the_upload(db_session, ctx):
    t, d, key = await _queued(db_session, ctx["files"], b"alpha beta gamma delta")
    await process_document(ctx, str(d.id), str(t.id))
    row = await _doc(db_session, d.id)
    assert (row.status, row.error, row.char_count) == ("ready", None, 22)
    n = (await db_session.execute(text("SELECT count(*) FROM chunks"))).scalar_one()
    assert n >= 1
    assert not (await _exists(ctx["files"], key))


async def _exists(files, key) -> bool:
    from app.core.filestore import FileStoreError

    try:
        await files.get(key)
    except FileStoreError:
        return False
    return True


async def test_empty_text_fails_with_a_safe_code_and_deletes_the_upload(db_session, ctx):
    t, d, key = await _queued(db_session, ctx["files"], b"   \n")
    await process_document(ctx, str(d.id), str(t.id))
    row = await _doc(db_session, d.id)
    assert (row.status, row.error) == ("failed", "no_text")
    assert not (await _exists(ctx["files"], key))


async def test_a_broken_docx_fails_as_unreadable(db_session, ctx):
    t, d, key = await _queued(db_session, ctx["files"], b"not a zip", source_type="docx")
    await process_document(ctx, str(d.id), str(t.id))
    row = await _doc(db_session, d.id)
    assert (row.status, row.error) == ("failed", "unreadable")
    assert not (await _exists(ctx["files"], key))


class _DownEmbedder:
    model_name = "down"

    async def embed(self, texts):
        from app.core.embedding import EmbeddingError

        raise EmbeddingError("provider said something private")


async def test_embedding_failure_is_a_safe_code_and_leaves_no_chunks(db_session, ctx):
    t, d, key = await _queued(db_session, ctx["files"], b"alpha beta gamma")
    await process_document({**ctx, "embedder": _DownEmbedder()}, str(d.id), str(t.id))
    row = await _doc(db_session, d.id)
    assert (row.status, row.error) == ("failed", "embedding_failed")
    assert (await db_session.execute(text("SELECT count(*) FROM chunks"))).scalar_one() == 0
    assert not (await _exists(ctx["files"], key))


async def test_a_job_for_another_tenant_changes_nothing(db_session, ctx):
    t, d, key = await _queued(db_session, ctx["files"], b"alpha beta")
    other = Tenant(name="Two", slug="two")
    db_session.add(other)
    await db_session.commit()
    await process_document(ctx, str(d.id), str(other.id))
    assert (await _doc(db_session, d.id)).status == "processing"


async def test_a_text_pdf_becomes_ready(db_session, ctx):
    from tests.pdf_factory import make_pdf

    data = make_pdf("Office opens at nine in the morning every weekday")
    t, d, key = await _queued(db_session, ctx["files"], data, source_type="pdf")
    await process_document(ctx, str(d.id), str(t.id))
    assert (await _doc(db_session, d.id)).status == "ready"
    joined = " ".join(r[0] for r in (await db_session.execute(text("SELECT content FROM chunks"))).all())
    assert "Office opens at nine" in joined and "%PDF" not in joined
    assert not (await _exists(ctx["files"], key))


async def test_a_scanned_pdf_fails_with_its_own_code(db_session, ctx):
    from tests.pdf_factory import make_pdf

    t, d, key = await _queued(db_session, ctx["files"], make_pdf(""), source_type="pdf")
    await process_document(ctx, str(d.id), str(t.id))
    row = await _doc(db_session, d.id)
    assert (row.status, row.error) == ("failed", "scanned_pdf")
    assert not (await _exists(ctx["files"], key))
