import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models import Tenant


async def test_id_is_uuid_v7(db_session):
    tenant = Tenant(name="Acme", slug="acme")
    db_session.add(tenant)
    await db_session.flush()

    assert tenant.id.version == 7

    pg_type = (
        await db_session.execute(
            text("SELECT pg_typeof(id)::text FROM tenants WHERE slug = 'acme'")
        )
    ).scalar_one()
    assert pg_type == "uuid"


async def test_timestamps_filled_by_database(db_session):
    tenant = Tenant(name="Acme", slug="acme")
    db_session.add(tenant)
    await db_session.flush()
    await db_session.refresh(tenant)

    assert tenant.created_at is not None
    assert tenant.updated_at is not None
    assert tenant.created_at.tzinfo is not None
    assert tenant.updated_at.tzinfo is not None
    assert tenant.created_at == tenant.updated_at


async def test_duplicate_slug_is_rejected(db_session):
    db_session.add(Tenant(name="First", slug="same-slug"))
    await db_session.flush()

    db_session.add(Tenant(name="Second", slug="same-slug"))
    with pytest.raises(IntegrityError) as exc_info:
        await db_session.flush()

    assert "uq_tenants_slug" in str(exc_info.value.orig)
    await db_session.rollback()


async def test_updated_at_moves_on_orm_update(db_session):
    tenant = Tenant(name="Before", slug="updated-at-test")
    db_session.add(tenant)
    await db_session.commit()
    await db_session.refresh(tenant)
    created_1 = tenant.created_at
    updated_1 = tenant.updated_at
    # refresh() transaction ێکی نوێی کردەوە. دەیبەستین، بۆ ئەوەی
    # UPDATE لە transaction ێکی نوێدا بێت، دوای sleep
    await db_session.commit()

    await asyncio.sleep(0.1)

    tenant.name = "After"
    await db_session.commit()
    await db_session.refresh(tenant)

    assert tenant.name == "After"
    assert tenant.created_at == created_1
    assert tenant.updated_at > updated_1
    assert tenant.updated_at - updated_1 >= timedelta(milliseconds=50)
