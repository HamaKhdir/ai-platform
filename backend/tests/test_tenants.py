import pytest
from sqlalchemy import text

from app.core.security import verify_password
from app.services.tenants import TenantError, create_tenant

PW = "a-long-enough-password"


async def counts(s):
    t = (await s.execute(text("SELECT count(*) FROM tenants"))).scalar_one()
    u = (await s.execute(text("SELECT count(*) FROM users"))).scalar_one()
    return t, u


async def test_creates_tenant_and_admin(db_session):
    t = await create_tenant(db_session, "Acme Ltd", "acme", "boss@acme.co.uk", PW)
    q = text("SELECT role, tenant_id FROM users WHERE email = 'boss@acme.co.uk'")
    role, tid = (await db_session.execute(q)).one()
    assert role == "admin" and tid == t.id
    await db_session.rollback()


async def test_email_is_lowercased(db_session):
    await create_tenant(db_session, "Acme", "acme", "  Boss@ACME.co.uk ", PW)
    q = text("SELECT email FROM users")
    assert (await db_session.execute(q)).scalar_one() == "boss@acme.co.uk"
    await db_session.rollback()


async def test_password_is_hashed_not_stored(db_session):
    await create_tenant(db_session, "Acme", "acme", "a@acme.co.uk", PW)
    h = (await db_session.execute(text("SELECT password_hash FROM users"))).scalar_one()
    assert h != PW and PW not in h and h.startswith("$argon2id$")
    await db_session.rollback()


async def test_admin_can_log_in_with_the_password(db_session):
    await create_tenant(db_session, "Acme", "acme", "a@acme.co.uk", PW)
    h = (await db_session.execute(text("SELECT password_hash FROM users"))).scalar_one()
    assert verify_password(h, PW) is True
    assert verify_password(h, PW + "x") is False
    await db_session.rollback()


async def test_duplicate_slug_raises_and_writes_no_user(db_session):
    await create_tenant(db_session, "One", "acme", "a@acme.co.uk", PW)
    sp = await db_session.begin_nested()
    with pytest.raises(TenantError):
        await create_tenant(db_session, "Two", "acme", "b@acme.co.uk", PW)
    await sp.rollback()
    assert await counts(db_session) == (1, 1)
    await db_session.rollback()


async def test_short_password_writes_nothing(db_session):
    with pytest.raises(TenantError):
        await create_tenant(db_session, "Acme", "acme", "a@acme.co.uk", "short")
    assert await counts(db_session) == (0, 0)


@pytest.mark.parametrize("slug", ["Acme", "-a", "a-", "a_b", "", "x" * 64])
async def test_bad_slug_writes_nothing(db_session, slug):
    with pytest.raises(TenantError):
        await create_tenant(db_session, "Acme", slug, "a@acme.co.uk", PW)
    assert await counts(db_session) == (0, 0)
