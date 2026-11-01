# ruff: noqa: F811
import pytest_asyncio
from sqlalchemy import text

from app.api.documents import MAX_FILE_BYTES, MAX_PDF_BYTES
from app.core.filestore import LocalFileStore
from tests.pdf_factory import make_pdf
from tests.test_documents import app_client, auth, seed  # noqa: F401
from tests.test_pending import FakeArq


def _pdf(data=None, name="Handbook.pdf"):
    return {"file": (name, data if data is not None else make_pdf("Office opens at nine"), "application/pdf")}


@pytest_asyncio.fixture
async def wired(app_client, tmp_path):
    app, c = app_client
    app.state.files = LocalFileStore(str(tmp_path))
    app.state.arq = FakeArq()
    return app, c, tmp_path


async def _rows(s):
    return (await s.execute(text("SELECT id, title, status, source_type, storage_key FROM documents"))).all()


async def test_pdf_is_accepted_stored_and_queued(wired, db_session):
    app, c, tmp = wired
    t1, _, u = await seed(db_session)
    r = await c.post("/documents/file", files=_pdf(), headers=auth(u, t1))
    assert r.status_code == 202
    [row] = await _rows(db_session)
    assert (row.title, row.status, row.source_type) == ("Handbook", "processing", "pdf")
    assert str(row.id) == r.json()["id"]
    assert await app.state.files.get(row.storage_key) == make_pdf("Office opens at nine")
    assert app.state.arq.calls == [("process_document", str(row.id), str(t1.id))]


async def test_pdf_over_the_limit_is_413_and_nothing_is_kept(wired, db_session):
    app, c, tmp = wired
    t1, _, u = await seed(db_session)
    r = await c.post("/documents/file", files=_pdf(b"0" * (MAX_PDF_BYTES + 1)), headers=auth(u, t1))
    assert r.status_code == 413
    assert await _rows(db_session) == [] and app.state.arq.calls == []


async def test_text_files_keep_the_small_limit(wired, db_session):
    app, c, tmp = wired
    t1, _, u = await seed(db_session)
    files = {"file": ("a.txt", b"a" * (MAX_FILE_BYTES + 1), "text/plain")}
    r = await c.post("/documents/file", files=files, headers=auth(u, t1))
    assert r.status_code == 413


async def test_queue_failure_is_503_and_leaves_nothing(wired, db_session):
    app, c, tmp = wired
    app.state.arq = FakeArq(result=None)
    t1, _, u = await seed(db_session)
    r = await c.post("/documents/file", files=_pdf(), headers=auth(u, t1))
    assert r.status_code == 503
    assert await _rows(db_session) == []
    assert not [p for p in tmp.rglob("*") if p.is_file()]


async def test_a_pdf_between_the_two_limits_is_accepted_but_text_is_not(wired, db_session):
    app, c, tmp = wired
    t1, _, u = await seed(db_session)
    big = make_pdf("Office opens at nine") + b"\n%" + b"0" * (3 * 1024 * 1024)
    r = await c.post("/documents/file", files=_pdf(big), headers=auth(u, t1))
    assert r.status_code == 202
    files = {"file": ("a.txt", b"a" * (3 * 1024 * 1024), "text/plain")}
    assert (await c.post("/documents/file", files=files, headers=auth(u, t1))).status_code == 413


async def test_deleting_a_queued_pdf_removes_its_stored_file(wired, db_session):
    app, c, tmp = wired
    t1, _, u = await seed(db_session)
    r = await c.post("/documents/file", files=_pdf(), headers=auth(u, t1))
    assert [p for p in tmp.rglob("*") if p.is_file()]
    d = await c.delete(f"/documents/{r.json()['id']}", headers=auth(u, t1))
    assert d.status_code == 204
    assert await _rows(db_session) == []
    assert not [p for p in tmp.rglob("*") if p.is_file()]


async def test_a_storage_failure_on_delete_does_not_block_the_deletion(wired, db_session):
    from app.core.filestore import FileStoreError

    app, c, tmp = wired
    t1, _, u = await seed(db_session)
    r = await c.post("/documents/file", files=_pdf(), headers=auth(u, t1))

    class Broken:
        async def delete(self, key):
            raise FileStoreError("delete failed")

    app.state.files = Broken()
    d = await c.delete(f"/documents/{r.json()['id']}", headers=auth(u, t1))
    assert d.status_code == 204
    assert await _rows(db_session) == []
