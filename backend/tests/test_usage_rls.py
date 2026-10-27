from datetime import date

from sqlalchemy import text

from app.models import Tenant, Usage

MONTH = date(2026, 10, 1)


async def _two_tenants(s):
    t1, t2 = Tenant(name="One", slug="one"), Tenant(name="Two", slug="two")
    s.add_all([t1, t2])
    await s.flush()
    s.add_all([Usage(tenant_id=t1.id, month=MONTH, questions=3),
               Usage(tenant_id=t2.id, month=MONTH, questions=9)])
    await s.flush()
    return t1, t2


async def _as_runtime(s, tenant_id):
    await s.execute(text("SET LOCAL ROLE app_runtime"))
    await s.execute(text("SELECT set_config('app.current_tenant', :t, true)"), {"t": str(tenant_id)})


async def test_each_tenant_sees_only_its_own_usage(db_session):
    t1, _ = await _two_tenants(db_session)
    await _as_runtime(db_session, t1.id)
    rows = (await db_session.execute(text("SELECT questions FROM usage"))).all()
    assert [r.questions for r in rows] == [3]


async def test_cannot_write_usage_for_another_tenant(db_session):
    import pytest
    from sqlalchemy.exc import DBAPIError

    t1, t2 = await _two_tenants(db_session)
    await _as_runtime(db_session, t1.id)
    with pytest.raises(DBAPIError):
        await db_session.execute(
            text("INSERT INTO usage (tenant_id, month, questions) VALUES (:t, '2026-11-01', 1)"),
            {"t": str(t2.id)},
        )


async def test_runtime_role_cannot_delete_usage(db_session):
    import pytest
    from sqlalchemy.exc import DBAPIError

    t1, _ = await _two_tenants(db_session)
    await _as_runtime(db_session, t1.id)
    with pytest.raises(DBAPIError):
        await db_session.execute(text("DELETE FROM usage"))
