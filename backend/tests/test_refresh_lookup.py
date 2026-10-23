import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.models import RefreshToken, Tenant, User

H = "a" * 64


async def _seed(session):
    t = Tenant(name="One", slug="one")
    session.add(t)
    await session.flush()
    u = User(tenant_id=t.id, email="a@x.com", password_hash="h")
    session.add(u)
    await session.flush()
    fam = uuid.uuid4()
    exp = datetime.now(timezone.utc) + timedelta(days=30)
    session.add(RefreshToken(tenant_id=t.id, user_id=u.id, family_id=fam,
                             token_hash=H, expires_at=exp))
    await session.flush()
    return t, u, fam


async def _lookup(session, h):
    q = text("SELECT * FROM lookup_refresh_token(:h)")
    return (await session.execute(q, {"h": h})).all()


async def _as_runtime(session):
    await session.execute(text("SET LOCAL ROLE app_runtime"))


async def test_lookup_finds_token_without_tenant_context(db_session):
    t, u, fam = await _seed(db_session)
    await _as_runtime(db_session)
    rows = await _lookup(db_session, H)
    assert len(rows) == 1
    assert tuple(rows[0]) == (t.id, u.id, fam)
    await db_session.rollback()


async def test_lookup_unknown_hash_returns_nothing(db_session):
    await _seed(db_session)
    await _as_runtime(db_session)
    assert await _lookup(db_session, "b" * 64) == []
    await db_session.rollback()


async def test_runtime_still_cannot_select_table_directly(db_session):
    await _seed(db_session)
    await _as_runtime(db_session)
    q = text("SELECT count(*) FROM refresh_tokens")
    assert (await db_session.execute(q)).scalar_one() == 0
    await db_session.rollback()


async def test_public_cannot_execute(db_session):
    s = db_session
    await s.execute(text("CREATE ROLE rl_probe NOLOGIN"))
    await s.execute(text("GRANT USAGE ON SCHEMA public TO rl_probe"))
    await s.execute(text("SET LOCAL ROLE rl_probe"))
    with pytest.raises(DBAPIError) as e:
        await _lookup(s, H)
    assert "permission denied" in str(e.value.orig)
    await s.rollback()
