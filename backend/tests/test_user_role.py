import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models import Tenant, User


async def _tenant(s):
    t = Tenant(name="One", slug="one")
    s.add(t)
    await s.flush()
    return t


async def test_role_defaults_to_member(db_session):
    t = await _tenant(db_session)
    u = User(tenant_id=t.id, email="a@x.com", password_hash="h")
    db_session.add(u)
    await db_session.flush()
    q = text("SELECT role FROM users WHERE id = :i")
    assert (await db_session.execute(q, {"i": u.id})).scalar_one() == "member"
    await db_session.rollback()


async def test_admin_role_is_accepted(db_session):
    t = await _tenant(db_session)
    u = User(tenant_id=t.id, email="a@x.com", password_hash="h", role="admin")
    db_session.add(u)
    await db_session.flush()
    q = text("SELECT role FROM users WHERE id = :i")
    assert (await db_session.execute(q, {"i": u.id})).scalar_one() == "admin"
    await db_session.rollback()


async def test_invalid_role_is_rejected(db_session):
    t = await _tenant(db_session)
    db_session.add(User(tenant_id=t.id, email="a@x.com", password_hash="h", role="root"))
    with pytest.raises(IntegrityError) as e:
        await db_session.flush()
    assert "ck_users_role_valid" in str(e.value.orig)
    await db_session.rollback()
