import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.models import RefreshToken, Tenant, User

NOW = datetime.now(timezone.utc)


async def _tenant(s, slug):
    t = Tenant(name=slug, slug=slug)
    s.add(t)
    await s.flush()
    u = User(tenant_id=t.id, email=f"{slug}@x.com", password_hash="h")
    s.add(u)
    await s.flush()
    return t, u


def _tok(t, u, h, days_from_now):
    return RefreshToken(
        tenant_id=t.id, user_id=u.id, family_id=uuid.uuid4(), token_hash=h,
        expires_at=NOW + timedelta(days=days_from_now),
    )


async def _purge(s):
    await s.execute(text("SET LOCAL ROLE app_runtime"))
    q = text("SELECT purge_expired_refresh_tokens()")
    return (await s.execute(q)).scalar_one()


async def _hashes(s):
    q = text("SELECT token_hash FROM refresh_tokens ORDER BY token_hash")
    return [r[0] for r in (await s.execute(q)).all()]


async def test_purge_deletes_only_old_expired(db_session):
    t, u = await _tenant(db_session, "one")
    db_session.add_all([
        _tok(t, u, "a" * 64, -10),
        _tok(t, u, "b" * 64, -2),
        _tok(t, u, "c" * 64, 5),
    ])
    await db_session.flush()
    await _purge(db_session)
    await db_session.execute(text("RESET ROLE"))
    assert await _hashes(db_session) == ["b" * 64, "c" * 64]
    await db_session.rollback()


async def test_purge_spans_all_tenants(db_session):
    t1, u1 = await _tenant(db_session, "one")
    t2, u2 = await _tenant(db_session, "two")
    db_session.add_all([_tok(t1, u1, "a" * 64, -10), _tok(t2, u2, "b" * 64, -10)])
    await db_session.flush()
    await _purge(db_session)
    await db_session.execute(text("RESET ROLE"))
    assert await _hashes(db_session) == []
    await db_session.rollback()


async def test_purge_returns_count(db_session):
    t, u = await _tenant(db_session, "one")
    db_session.add_all([_tok(t, u, "a" * 64, -10), _tok(t, u, "b" * 64, -9)])
    await db_session.flush()
    assert await _purge(db_session) == 2
    await db_session.rollback()


async def test_public_cannot_purge(db_session):
    s = db_session
    await s.execute(text("CREATE ROLE purge_probe NOLOGIN"))
    await s.execute(text("GRANT USAGE ON SCHEMA public TO purge_probe"))
    await s.execute(text("SET LOCAL ROLE purge_probe"))
    with pytest.raises(DBAPIError) as e:
        await s.execute(text("SELECT purge_expired_refresh_tokens()"))
    assert "permission denied" in str(e.value.orig)
    await s.rollback()
