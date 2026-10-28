import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.models import Document, Tenant


async def _tenant(s):
    t = Tenant(name="One", slug="one")
    s.add(t)
    await s.flush()
    return t


async def test_new_documents_are_ready_by_default(db_session):
    t = await _tenant(db_session)
    d = Document(tenant_id=t.id, title="D")
    db_session.add(d)
    await db_session.flush()
    await db_session.refresh(d)
    assert (d.status, d.error) == ("ready", None)


async def test_database_rejects_unknown_statuses(db_session):
    t = await _tenant(db_session)
    db_session.add(Document(tenant_id=t.id, title="D"))
    await db_session.flush()
    with pytest.raises(DBAPIError):
        await db_session.execute(text("UPDATE documents SET status = 'bogus'"))
