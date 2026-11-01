# ruff: noqa: F811
from datetime import UTC, datetime

from app.models import Document
from tests.test_documents import app_client, auth, seed  # noqa: F401


async def test_lists_newest_first_without_text(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session)
    db_session.add_all([
        Document(
            tenant_id=t1.id, title="Old", source_type="txt", char_count=5,
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
        Document(
            tenant_id=t1.id, title="New", source_type="docx", char_count=9,
            created_at=datetime(2026, 2, 1, tzinfo=UTC),
        ),
    ])
    await db_session.commit()
    r = await c.get("/documents", headers=auth(u, t1))
    assert r.status_code == 200
    body = r.json()
    assert [d["title"] for d in body] == ["New", "Old"]
    assert set(body[0]) == {
        "id", "title", "source_type", "char_count", "created_at", "status", "error",
    }
    assert (body[0]["status"], body[0]["error"]) == ("ready", None)


async def test_other_tenants_documents_are_hidden(app_client, db_session):
    _, c = app_client
    t1, t2, u = await seed(db_session)
    db_session.add(Document(tenant_id=t2.id, title="Secret"))
    await db_session.commit()
    r = await c.get("/documents", headers=auth(u, t1))
    assert r.json() == []


async def test_member_is_403_and_no_token_is_401(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session, role="member")
    assert (await c.get("/documents", headers=auth(u, t1))).status_code == 403
    assert (await c.get("/documents")).status_code == 401


async def test_lists_processing_and_failed_documents_with_their_state(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session)
    db_session.add_all([
        Document(tenant_id=t1.id, title="Queued", source_type="pdf", status="processing",
                 created_at=datetime(2026, 1, 1, tzinfo=UTC)),
        Document(tenant_id=t1.id, title="Scan", source_type="pdf", status="failed", error="scanned_pdf",
                 created_at=datetime(2026, 2, 1, tzinfo=UTC)),
    ])
    await db_session.commit()
    body = (await c.get("/documents", headers=auth(u, t1))).json()
    assert [(d["title"], d["status"], d["error"]) for d in body] == [
        ("Scan", "failed", "scanned_pdf"), ("Queued", "processing", None),
    ]
