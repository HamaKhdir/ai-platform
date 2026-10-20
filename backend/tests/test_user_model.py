import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models import Tenant, User


async def _make_tenant(session, slug: str) -> Tenant:
    tenant = Tenant(name=slug.title(), slug=slug)
    session.add(tenant)
    await session.flush()
    return tenant


async def test_user_requires_existing_tenant(db_session):
    db_session.add(
        User(tenant_id=uuid.uuid4(), email="a@x.com", password_hash="not-a-real-hash")
    )
    with pytest.raises(IntegrityError) as exc_info:
        await db_session.flush()

    assert "fk_users_tenant_id_tenants" in str(exc_info.value.orig)
    await db_session.rollback()


async def test_email_must_be_lowercase(db_session):
    tenant = await _make_tenant(db_session, "acme")
    db_session.add(
        User(tenant_id=tenant.id, email="Alice@x.com", password_hash="not-a-real-hash")
    )
    with pytest.raises(IntegrityError) as exc_info:
        await db_session.flush()

    assert "ck_users_email_lowercase" in str(exc_info.value.orig)
    await db_session.rollback()


async def test_same_email_in_two_tenants_is_allowed(db_session):
    t1 = await _make_tenant(db_session, "acme")
    t2 = await _make_tenant(db_session, "globex")
    db_session.add(User(tenant_id=t1.id, email="a@x.com", password_hash="not-a-real-hash"))
    db_session.add(User(tenant_id=t2.id, email="a@x.com", password_hash="not-a-real-hash"))
    await db_session.flush()

    count = (await db_session.execute(text("SELECT count(*) FROM users"))).scalar_one()
    assert count == 2


async def test_same_email_in_same_tenant_is_rejected(db_session):
    tenant = await _make_tenant(db_session, "acme")
    db_session.add(
        User(tenant_id=tenant.id, email="a@x.com", password_hash="not-a-real-hash")
    )
    await db_session.flush()

    db_session.add(
        User(tenant_id=tenant.id, email="a@x.com", password_hash="not-a-real-hash")
    )
    with pytest.raises(IntegrityError) as exc_info:
        await db_session.flush()

    assert "uq_users_tenant_id_email" in str(exc_info.value.orig)
    await db_session.rollback()


async def test_deleting_tenant_deletes_its_users(db_session):
    tenant = await _make_tenant(db_session, "acme")
    db_session.add(
        User(tenant_id=tenant.id, email="a@x.com", password_hash="not-a-real-hash")
    )
    await db_session.flush()

    before = (await db_session.execute(text("SELECT count(*) FROM users"))).scalar_one()
    assert before == 1

    await db_session.execute(text("DELETE FROM tenants WHERE id = :id"), {"id": tenant.id})

    after = (await db_session.execute(text("SELECT count(*) FROM users"))).scalar_one()
    assert after == 0
