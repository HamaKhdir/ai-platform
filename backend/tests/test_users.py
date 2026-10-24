import pytest
from sqlalchemy import text

from app.models import Tenant
from app.services.users import UserError, create_user, update_user

PW = "a-long-enough-password"


async def tenants(s):
    t1, t2 = Tenant(name="One", slug="one"), Tenant(name="Two", slug="two")
    s.add_all([t1, t2])
    await s.flush()
    return t1, t2


async def count(s):
    return (await s.execute(text("SELECT count(*) FROM users"))).scalar_one()


async def test_create_defaults_to_member_and_lowercases(db_session):
    t1, _ = await tenants(db_session)
    u = await create_user(db_session, t1.id, "  Bob@ACME.co.uk ", PW)
    assert (u.email, u.role) == ("bob@acme.co.uk", "member")
    await db_session.rollback()


async def test_password_is_hashed(db_session):
    t1, _ = await tenants(db_session)
    u = await create_user(db_session, t1.id, "a@x.com", PW)
    assert u.password_hash.startswith("$argon2id$")
    assert PW not in u.password_hash
    await db_session.rollback()


@pytest.mark.parametrize("email,pw,role,code", [
    ("nope", PW, "member", "invalid_email"),
    ("a@x.com", "short", "member", "weak_password"),
    ("a@x.com", PW, "root", "invalid_role"),
])
async def test_invalid_input_writes_nothing(db_session, email, pw, role, code):
    t1, _ = await tenants(db_session)
    with pytest.raises(UserError) as e:
        await create_user(db_session, t1.id, email, pw, role)
    assert e.value.code == code
    assert await count(db_session) == 0
    await db_session.rollback()


async def test_duplicate_email_is_exists_and_session_stays_usable(db_session):
    t1, _ = await tenants(db_session)
    await create_user(db_session, t1.id, "a@x.com", PW)
    with pytest.raises(UserError) as e:
        await create_user(db_session, t1.id, "A@x.com", PW)
    assert e.value.code == "exists"
    assert await count(db_session) == 1
    await db_session.rollback()


async def _admin(s, t, email="a@x.com"):
    u = await create_user(s, t.id, email, PW, "admin")
    await s.flush()
    return u


async def test_last_admin_cannot_be_demoted_or_deactivated(db_session):
    t1, _ = await tenants(db_session)
    a = await _admin(db_session, t1)
    for kw in ({"role": "member"}, {"is_active": False}):
        with pytest.raises(UserError) as e:
            await update_user(db_session, a.id, **kw)
        assert e.value.code == "last_admin"
    await db_session.rollback()


async def test_admin_can_be_demoted_when_another_exists(db_session):
    t1, _ = await tenants(db_session)
    a = await _admin(db_session, t1)
    await _admin(db_session, t1, "b@x.com")
    u = await update_user(db_session, a.id, role="member")
    assert u.role == "member"
    await db_session.rollback()


async def test_unknown_user_is_not_found(db_session):
    import uuid

    with pytest.raises(UserError) as e:
        await update_user(db_session, uuid.uuid4(), role="admin")
    assert e.value.code == "not_found"


async def test_deactivating_revokes_all_refresh_tokens(db_session):
    import uuid
    from datetime import UTC, datetime, timedelta

    from app.models import RefreshToken

    t1, _ = await tenants(db_session)
    await _admin(db_session, t1)
    m = await create_user(db_session, t1.id, "m@x.com", PW)
    await db_session.flush()
    for i in range(2):
        db_session.add(RefreshToken(
            tenant_id=t1.id, user_id=m.id, token_hash=f"{i:064d}",
            family_id=uuid.uuid4(), expires_at=datetime.now(UTC) + timedelta(days=1)))
    await db_session.flush()
    await update_user(db_session, m.id, is_active=False)
    q = text("SELECT count(*) FROM refresh_tokens WHERE revoked_at IS NULL")
    assert (await db_session.execute(q)).scalar_one() == 0
    await db_session.rollback()


async def test_other_tenant_user_is_not_found_under_rls(db_session):
    t1, t2 = await tenants(db_session)
    other = await create_user(db_session, t2.id, "o@x.com", PW)
    await db_session.flush()
    await db_session.execute(text("SET LOCAL ROLE app_runtime"))
    q = text("SELECT set_config('app.current_tenant', :t, true)")
    await db_session.execute(q, {"t": str(t1.id)})
    with pytest.raises(UserError) as e:
        await update_user(db_session, other.id, role="admin")
    assert e.value.code == "not_found"
    await db_session.rollback()


async def test_concurrent_demotions_keep_one_admin(db_session, db_engine):
    import asyncio

    from sqlalchemy.ext.asyncio import async_sessionmaker

    t1, _ = await tenants(db_session)
    a = await _admin(db_session, t1, "a@x.com")
    b = await _admin(db_session, t1, "b@x.com")
    await db_session.commit()
    maker = async_sessionmaker(db_engine, expire_on_commit=False)

    async def deactivate(user_id):
        async with maker() as s:
            async with s.begin():
                await update_user(s, user_id, is_active=False)
                await asyncio.sleep(0.3)

    results = await asyncio.gather(deactivate(a.id), deactivate(b.id), return_exceptions=True)
    failures = [r for r in results if isinstance(r, UserError)]
    assert len(failures) == 1 and failures[0].code == "last_admin"
    q = text("SELECT count(*) FROM users WHERE role = 'admin' AND is_active")
    assert (await db_session.execute(q)).scalar_one() == 1
