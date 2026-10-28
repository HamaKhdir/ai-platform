# ruff: noqa: F811
from datetime import UTC, datetime
from uuid import uuid4

from app.api.audit import router
from app.models import AuditLog
from tests.test_documents import app_client, auth, seed  # noqa: F401


def _row(tenant_id, user_id, title, month):
    return AuditLog(
        tenant_id=tenant_id, user_id=user_id, action="document.delete", target_id=uuid4(),
        target_title=title, created_at=datetime(2026, month, 1, tzinfo=UTC),
    )


async def test_lists_newest_first(app_client, db_session):
    app, c = app_client
    app.include_router(router)
    t1, _, u = await seed(db_session)
    db_session.add_all([_row(t1.id, u.id, "Old", 1), _row(t1.id, u.id, "New", 2)])
    await db_session.commit()
    r = await c.get("/audit", headers=auth(u, t1))
    assert r.status_code == 200
    assert [x["target_title"] for x in r.json()] == ["New", "Old"]
    assert set(r.json()[0]) == {"id", "user_id", "user_email", "action", "target_id", "target_title", "created_at"}


async def test_other_tenants_entries_are_hidden(app_client, db_session):
    app, c = app_client
    app.include_router(router)
    t1, t2, u = await seed(db_session)
    db_session.add(_row(t2.id, u.id, "Secret", 1))
    await db_session.commit()
    assert (await c.get("/audit", headers=auth(u, t1))).json() == []


async def test_member_is_403_and_no_token_is_401(app_client, db_session):
    app, c = app_client
    app.include_router(router)
    t1, _, u = await seed(db_session, role="member")
    assert (await c.get("/audit", headers=auth(u, t1))).status_code == 403
    assert (await c.get("/audit")).status_code == 401


async def test_result_is_capped(app_client, db_session, monkeypatch):
    from app.api import audit as audit_module

    monkeypatch.setattr(audit_module, "AUDIT_LIMIT", 2)
    app, c = app_client
    app.include_router(router)
    t1, _, u = await seed(db_session)
    db_session.add_all([_row(t1.id, u.id, f"D{m}", m) for m in (1, 2, 3)])
    await db_session.commit()
    r = await c.get("/audit", headers=auth(u, t1))
    assert [x["target_title"] for x in r.json()] == ["D3", "D2"]


async def test_shows_the_admins_email_or_none_for_an_unknown_user(app_client, db_session):
    app, c = app_client
    app.include_router(router)
    t1, _, u = await seed(db_session)
    db_session.add_all([_row(t1.id, u.id, "Known", 2), _row(t1.id, uuid4(), "Gone", 1)])
    await db_session.commit()
    body = (await c.get("/audit", headers=auth(u, t1))).json()
    assert [(x["target_title"], x["user_email"]) for x in body] == [("Known", "a@x.com"), ("Gone", None)]
