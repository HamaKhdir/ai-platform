import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.models import RefreshToken, Tenant, User


async def _seed(session):
    t1, t2 = Tenant(name="One", slug="one"), Tenant(name="Two", slug="two")
    session.add_all([t1, t2])
    await session.flush()
    u1 = User(tenant_id=t1.id, email="a@x.com", password_hash="h")
    u2 = User(tenant_id=t2.id, email="b@x.com", password_hash="h")
    session.add_all([u1, u2])
    await session.flush()
    exp = datetime.now(UTC) + timedelta(days=30)
    for i, (t, u) in enumerate(((t1, u1), (t2, u2))):
        session.add(
            RefreshToken(
                tenant_id=t.id, user_id=u.id, family_id=uuid.uuid4(),
                token_hash=f"{i}" * 64, expires_at=exp,
            )
        )
    await session.flush()
    return t1, t2, u1, u2


async def _as_runtime(session, tenant_id=None):
    await session.execute(text("SET LOCAL ROLE app_runtime"))
    if tenant_id is not None:
        await session.execute(
            text("SELECT set_config('app.current_tenant', :t, true)"),
            {"t": str(tenant_id)},
        )


async def _count(session):
    return (await session.execute(text("SELECT count(*) FROM refresh_tokens"))).scalar_one()


async def test_no_tenant_sees_no_tokens(db_session):
    await _seed(db_session)
    await _as_runtime(db_session)
    assert await _count(db_session) == 0
    await db_session.rollback()


async def test_tenant_sees_only_its_own_tokens(db_session):
    t1, _, _, _ = await _seed(db_session)
    await _as_runtime(db_session, t1.id)
    assert await _count(db_session) == 1
    h = (await db_session.execute(text("SELECT token_hash FROM refresh_tokens"))).scalar_one()
    assert h == "0" * 64
    await db_session.rollback()


async def test_insert_for_other_tenant_is_rejected(db_session):
    t1, t2, u1, u2 = await _seed(db_session)
    await _as_runtime(db_session, t1.id)
    with pytest.raises(DBAPIError) as e:
        await db_session.execute(
            text(
                "INSERT INTO refresh_tokens (id, tenant_id, user_id, family_id, token_hash, expires_at) "
                "VALUES (gen_random_uuid(), :t, :u, gen_random_uuid(), 'x', now())"
            ),
            {"t": t2.id, "u": u2.id},
        )
    assert "row-level security" in str(e.value.orig)
    await db_session.rollback()


async def test_deleting_user_cascades_to_tokens(db_session):
    _, _, u1, _ = await _seed(db_session)
    assert await _count(db_session) == 2
    await db_session.execute(text("DELETE FROM users WHERE id = :i"), {"i": u1.id})
    assert await _count(db_session) == 1
    await db_session.rollback()


async def test_app_runtime_can_delete_only_its_own_tokens(db_session):
    t1, _, _, _ = await _seed(db_session)
    await _as_runtime(db_session, t1.id)
    mine = await db_session.execute(text("DELETE FROM refresh_tokens"))
    assert mine.rowcount == 1
    await db_session.rollback()


async def test_empty_setting_on_same_connection_sees_no_tokens(db_engine):
    async with db_engine.connect() as conn:
        await conn.execute(text("TRUNCATE chunks, documents, refresh_tokens, users, tenants"))
        await conn.commit()
        async with conn.begin():
            tid = (await conn.execute(text(
                "INSERT INTO tenants (id, name, slug) VALUES (gen_random_uuid(), 'T', 't') RETURNING id"
            ))).scalar_one()
            uid = (await conn.execute(text(
                "INSERT INTO users (id, tenant_id, email, password_hash) "
                "VALUES (gen_random_uuid(), :t, 'a@x.com', 'h') RETURNING id"
            ), {"t": tid})).scalar_one()
            await conn.execute(text(
                "INSERT INTO refresh_tokens (id, tenant_id, user_id, family_id, token_hash, expires_at) "
                "VALUES (gen_random_uuid(), :t, :u, gen_random_uuid(), 'h', now())"
            ), {"t": tid, "u": uid})
        async with conn.begin():
            await conn.execute(text("SET LOCAL ROLE app_runtime"))
            await conn.execute(text("SELECT set_config('app.current_tenant', :t, true)"), {"t": str(tid)})
            assert (await conn.execute(text("SELECT count(*) FROM refresh_tokens"))).scalar_one() == 1
        async with conn.begin():
            raw = (await conn.execute(text("SELECT current_setting('app.current_tenant', true)"))).scalar_one()
            assert raw == ""
            await conn.execute(text("SET LOCAL ROLE app_runtime"))
            assert (await conn.execute(text("SELECT count(*) FROM refresh_tokens"))).scalar_one() == 0
        await conn.execute(text("TRUNCATE chunks, documents, refresh_tokens, users, tenants"))
        await conn.commit()
