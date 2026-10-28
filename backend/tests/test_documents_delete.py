# ruff: noqa: F811
import uuid

from sqlalchemy import text

from app.core.embedding import FakeEmbedder
from app.models import Chunk, Document
from tests.test_documents import app_client, auth, seed  # noqa: F401


async def _doc_with_chunk(s, tenant_id, title="D"):
    doc = Document(tenant_id=tenant_id, title=title)
    s.add(doc)
    await s.flush()
    (vec,) = await FakeEmbedder().embed(["x"])
    s.add(Chunk(tenant_id=tenant_id, document_id=doc.id, position=0, content="x",
                embedding=vec, embedding_model="fake-1536"))
    await s.commit()
    return doc.id


async def _count(s, table):
    return (await s.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()


async def test_delete_removes_document_and_its_chunks(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session)
    doc_id = await _doc_with_chunk(db_session, t1.id)
    r = await c.delete(f"/documents/{doc_id}", headers=auth(u, t1))
    assert r.status_code == 204
    assert await _count(db_session, "documents") == 0
    assert await _count(db_session, "chunks") == 0


async def test_unknown_and_other_tenant_documents_are_404(app_client, db_session):
    _, c = app_client
    t1, t2, u = await seed(db_session)
    other = await _doc_with_chunk(db_session, t2.id, "Secret")
    assert (await c.delete(f"/documents/{uuid.uuid4()}", headers=auth(u, t1))).status_code == 404
    assert (await c.delete(f"/documents/{other}", headers=auth(u, t1))).status_code == 404
    assert await _count(db_session, "documents") == 1


async def test_member_is_403_and_no_token_is_401(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session, role="member")
    doc_id = await _doc_with_chunk(db_session, t1.id)
    assert (await c.delete(f"/documents/{doc_id}", headers=auth(u, t1))).status_code == 403
    assert (await c.delete(f"/documents/{doc_id}")).status_code == 401
    assert await _count(db_session, "documents") == 1


async def _audit(s):
    q = "SELECT user_id, action, target_id, target_title, tenant_id FROM audit_log"
    return (await s.execute(text(q))).all()


async def test_delete_writes_an_audit_row(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session)
    doc_id = await _doc_with_chunk(db_session, t1.id, "Policy")
    assert (await c.delete(f"/documents/{doc_id}", headers=auth(u, t1))).status_code == 204
    (row,) = await _audit(db_session)
    assert (row.user_id, row.action, row.target_id, row.target_title, row.tenant_id) == (
        u.id, "document.delete", doc_id, "Policy", t1.id)


async def test_failed_deletes_write_no_audit_row(app_client, db_session):
    _, c = app_client
    t1, t2, u = await seed(db_session)
    other = await _doc_with_chunk(db_session, t2.id, "Secret")
    await c.delete(f"/documents/{uuid.uuid4()}", headers=auth(u, t1))
    await c.delete(f"/documents/{other}", headers=auth(u, t1))
    assert await _audit(db_session) == []
