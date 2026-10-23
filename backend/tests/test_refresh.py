
from sqlalchemy import text

from app.core.refresh import REUSED, find_owner, hash_token, issue, rotate
from app.models import Tenant, User


async def _setup(s):
    t = Tenant(name="One", slug="one")
    s.add(t)
    await s.flush()
    u = User(tenant_id=t.id, email="a@x.com", password_hash="h")
    s.add(u)
    await s.flush()
    return t, u


async def _runtime(s, tenant_id):
    await s.execute(text("SET LOCAL ROLE app_runtime"))
    q = text("SELECT set_config('app.current_tenant', :t, true)")
    await s.execute(q, {"t": str(tenant_id)})


async def _row(s, raw):
    q = text("SELECT family_id, used_at, revoked_at FROM refresh_tokens "
             "WHERE token_hash = :h")
    return (await s.execute(q, {"h": hash_token(raw)})).first()


async def test_issue_stores_only_hash(db_session):
    t, u = await _setup(db_session)
    await _runtime(db_session, t.id)
    raw = await issue(db_session, u.id, t.id)
    q = text("SELECT count(*) FROM refresh_tokens WHERE token_hash = :r")
    assert (await db_session.execute(q, {"r": raw})).scalar_one() == 0
    assert await _row(db_session, raw) is not None
    assert len(hash_token(raw)) == 64
    await db_session.rollback()


async def test_find_owner_returns_ids(db_session):
    t, u = await _setup(db_session)
    await _runtime(db_session, t.id)
    raw = await issue(db_session, u.id, t.id)
    owner = await find_owner(db_session, raw)
    assert owner[0] == t.id and owner[1] == u.id
    assert await find_owner(db_session, "nope") is None
    await db_session.rollback()


async def test_rotate_same_family_and_marks_old_used(db_session):
    t, u = await _setup(db_session)
    await _runtime(db_session, t.id)
    old = await issue(db_session, u.id, t.id)
    new = await rotate(db_session, old)
    assert isinstance(new, str) and new != old
    a, b = await _row(db_session, old), await _row(db_session, new)
    assert a.family_id == b.family_id and a.used_at is not None
    await db_session.rollback()


async def test_reuse_revokes_whole_family(db_session):
    t, u = await _setup(db_session)
    await _runtime(db_session, t.id)
    old = await issue(db_session, u.id, t.id)
    new = await rotate(db_session, old)
    assert await rotate(db_session, old) is REUSED
    assert (await _row(db_session, new)).revoked_at is not None
    assert await rotate(db_session, new) is REUSED
    await db_session.rollback()


async def test_unknown_token_is_none(db_session):
    t, _ = await _setup(db_session)
    await _runtime(db_session, t.id)
    assert await rotate(db_session, "nope") is None
    await db_session.rollback()


async def test_expired_token_is_none(db_session):
    t, u = await _setup(db_session)
    await _runtime(db_session, t.id)
    raw = await issue(db_session, u.id, t.id)
    await db_session.execute(
        text("UPDATE refresh_tokens SET expires_at = now() - interval '1 day'"))
    assert await rotate(db_session, raw) is None
    await db_session.rollback()


async def test_concurrent_rotate_yields_exactly_one_new_token(db_engine):
    import asyncio

    from sqlalchemy.ext.asyncio import AsyncSession

    async with AsyncSession(db_engine, expire_on_commit=False) as s:
        await s.execute(text("TRUNCATE chunks, documents, refresh_tokens, users, tenants"))
        t, u = await _setup(s)
        raw = await issue(s, u.id, t.id)
        await s.commit()
        tid = t.id

    async def attempt():
        async with AsyncSession(db_engine, expire_on_commit=False) as s2:
            async with s2.begin():
                await _runtime(s2, tid)
                return await rotate(s2, raw)

    results = await asyncio.gather(*[attempt() for _ in range(20)])
    news = [r for r in results if isinstance(r, str)]
    assert len(news) == 1
    async with AsyncSession(db_engine) as s:
        await s.execute(text("TRUNCATE chunks, documents, refresh_tokens, users, tenants"))
        await s.commit()
