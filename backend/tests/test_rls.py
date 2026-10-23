import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.models import Tenant, User


async def _seed(session):
    t1 = Tenant(name="One", slug="one")
    t2 = Tenant(name="Two", slug="two")
    session.add_all([t1, t2])
    await session.flush()
    session.add_all(
        [
            User(tenant_id=t1.id, email="a@x.com", password_hash="not-a-real-hash"),
            User(tenant_id=t2.id, email="b@x.com", password_hash="not-a-real-hash"),
        ]
    )
    await session.flush()
    return t1, t2


async def _as_runtime(session, tenant_id=None):
    await session.execute(text("SET LOCAL ROLE app_runtime"))
    if tenant_id is not None:
        await session.execute(
            text("SELECT set_config('app.current_tenant', :t, true)"),
            {"t": str(tenant_id)},
        )


async def _count(session, sql="SELECT count(*) FROM users"):
    return (await session.execute(text(sql))).scalar_one()


async def test_set_role_drops_superuser_and_rls_applies(db_session):
    tenant = Tenant(name="Acme", slug="acme")
    db_session.add(tenant)
    await db_session.flush()
    db_session.add(
        User(tenant_id=tenant.id, email="a@x.com", password_hash="not-a-real-hash")
    )
    await db_session.flush()

    as_admin = (
        await db_session.execute(text("SELECT count(*) FROM users"))
    ).scalar_one()
    assert as_admin == 1

    original = (
        await db_session.execute(text("SELECT CAST(session_user AS text)"))
    ).scalar_one()

    await db_session.execute(text("SET LOCAL ROLE app_runtime"))

    row = (
        await db_session.execute(
            text(
                "SELECT CAST(current_user AS text), CAST(session_user AS text), "
                "r.rolsuper, r.rolbypassrls "
                "FROM pg_roles r WHERE r.rolname = current_user"
            )
        )
    ).one()
    assert row[0] == "app_runtime"
    assert row[1] == original
    assert row[2] is False
    assert row[3] is False

    as_runtime = (
        await db_session.execute(text("SELECT count(*) FROM users"))
    ).scalar_one()
    assert as_runtime == 0

    await db_session.rollback()


async def test_no_tenant_set_sees_nothing(db_session):
    await _seed(db_session)
    await _as_runtime(db_session)
    assert await _count(db_session) == 0
    await db_session.rollback()


async def test_tenant_sees_only_its_own_users(db_session):
    t1, _ = await _seed(db_session)
    await _as_runtime(db_session, t1.id)
    assert await _count(db_session) == 1
    email = (await db_session.execute(text("SELECT email FROM users"))).scalar_one()
    assert email == "a@x.com"
    await db_session.rollback()


async def test_setting_does_not_leak_after_commit(db_session):
    t1, _ = await _seed(db_session)
    await db_session.commit()

    original = (
        await db_session.execute(text("SELECT CAST(session_user AS text)"))
    ).scalar_one()
    await db_session.commit()

    await _as_runtime(db_session, t1.id)
    assert await _count(db_session) == 1
    await db_session.commit()

    # transaction ێکی نوێ: ڕۆڵ و گۆڕاوەکە نابێت بمێنن
    current = (await db_session.execute(text("SELECT CAST(current_user AS text)"))).scalar_one()
    assert current == original
    setting = (
        await db_session.execute(text("SELECT current_setting('app.current_tenant', true)"))
    ).scalar_one()
    assert setting in (None, "")

    await db_session.execute(text("SET LOCAL ROLE app_runtime"))
    assert await _count(db_session) == 0
    await db_session.rollback()


async def test_insert_into_other_tenant_is_rejected(db_session):
    t1, t2 = await _seed(db_session)
    await _as_runtime(db_session, t1.id)
    with pytest.raises(DBAPIError) as exc_info:
        await db_session.execute(
            text(
                "INSERT INTO users (id, tenant_id, email, password_hash) "
                "VALUES (gen_random_uuid(), :t, 'evil@x.com', 'h')"
            ),
            {"t": t2.id},
        )
    assert "row-level security" in str(exc_info.value.orig)
    await db_session.rollback()


async def test_update_other_tenant_rows_changes_nothing(db_session):
    t1, t2 = await _seed(db_session)
    await _as_runtime(db_session, t1.id)
    result = await db_session.execute(
        text("UPDATE users SET email = 'z@x.com' WHERE tenant_id = :t"), {"t": t2.id}
    )
    assert result.rowcount == 0
    await db_session.rollback()


async def test_runtime_cannot_write_tenants(db_session):
    t1, _ = await _seed(db_session)
    await _as_runtime(db_session, t1.id)
    with pytest.raises(DBAPIError) as exc_info:
        await db_session.execute(
            text("INSERT INTO tenants (id, name, slug) VALUES (gen_random_uuid(), 'E', 'e')")
        )
    assert "permission denied" in str(exc_info.value.orig)
    await db_session.rollback()

    await _as_runtime(db_session, t1.id)
    with pytest.raises(DBAPIError) as exc_info:
        await db_session.execute(text("DELETE FROM tenants"))
    assert "permission denied" in str(exc_info.value.orig)
    await db_session.rollback()


async def test_deleting_tenant_cascades_to_users(db_session):
    t1, t2 = await _seed(db_session)
    assert await _count(db_session) == 2

    await db_session.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": t2.id})

    assert await _count(db_session) == 1
    email = (await db_session.execute(text("SELECT email FROM users"))).scalar_one()
    assert email == "a@x.com"
    await db_session.rollback()


async def test_empty_setting_on_same_connection_sees_nothing(db_engine):
    """After a transaction that used set_config(..., true), the setting on the
    SAME connection becomes an empty string, not NULL. The policy must treat
    that as no tenant (NULLIF) instead of failing with invalid uuid syntax."""
    async with db_engine.connect() as conn:
        await conn.execute(text("TRUNCATE refresh_tokens, users, tenants"))
        await conn.commit()

        t1 = Tenant(name="One", slug="one")
        async with conn.begin():
            await conn.execute(
                text("INSERT INTO tenants (id, name, slug) VALUES (gen_random_uuid(), 'One', 'one')")
            )
            tid = (await conn.execute(text("SELECT id FROM tenants WHERE slug = 'one'"))).scalar_one()
            await conn.execute(
                text(
                    "INSERT INTO users (id, tenant_id, email, password_hash) "
                    "VALUES (gen_random_uuid(), :t, 'a@x.com', 'h')"
                ),
                {"t": tid},
            )

        async with conn.begin():
            await conn.execute(text("SET LOCAL ROLE app_runtime"))
            await conn.execute(
                text("SELECT set_config('app.current_tenant', :t, true)"), {"t": str(tid)}
            )
            seen = (await conn.execute(text("SELECT count(*) FROM users"))).scalar_one()
            assert seen == 1

        async with conn.begin():
            raw = (
                await conn.execute(text("SELECT current_setting('app.current_tenant', true)"))
            ).scalar_one()
            assert raw == ""  # NOT None: this is the case NULLIF protects
            await conn.execute(text("SET LOCAL ROLE app_runtime"))
            seen = (await conn.execute(text("SELECT count(*) FROM users"))).scalar_one()
            assert seen == 0

        await conn.execute(text("TRUNCATE refresh_tokens, users, tenants"))
        await conn.commit()
