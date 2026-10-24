import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import Session

from app.api.admin import router
from app.api.deps import get_session_factory
from app.core.security import create_access_token
from app.models import Tenant, User


@pytest_asyncio.fixture
async def client(db_engine, redis_client):
    maker = async_sessionmaker(
        db_engine, expire_on_commit=False, info={"as_runtime": True}
    )

    @event.listens_for(Session, "after_begin")
    def _as_runtime(session, transaction, connection):
        if session.info.get("as_runtime"):
            connection.exec_driver_sql("SET LOCAL ROLE app_runtime")

    app = FastAPI()
    app.state.redis = redis_client
    app.include_router(router)
    app.dependency_overrides[get_session_factory] = lambda: maker
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            yield c
    finally:
        event.remove(Session, "after_begin", _as_runtime)


async def _seed(s, role="admin", active=True):
    t1, t2 = Tenant(name="One", slug="one"), Tenant(name="Two", slug="two")
    s.add_all([t1, t2])
    await s.flush()
    me = User(tenant_id=t1.id, email="a@x.com", password_hash="h", role=role, is_active=active)
    peer = User(tenant_id=t1.id, email="b@x.com", password_hash="h")
    other = User(tenant_id=t2.id, email="c@x.com", password_hash="h", role="admin")
    s.add_all([me, peer, other])
    await s.commit()
    return t1, me


def _auth(user, tenant):
    return {"Authorization": f"Bearer {create_access_token(user.id, tenant.id)}"}


async def test_admin_lists_own_tenant_users(client, db_session):
    t, me = await _seed(db_session)
    r = await client.get("/admin/users", headers=_auth(me, t))
    assert r.status_code == 200
    assert [u["email"] for u in r.json()] == ["a@x.com", "b@x.com"]


async def test_response_has_no_password_hash(client, db_session):
    t, me = await _seed(db_session)
    r = await client.get("/admin/users", headers=_auth(me, t))
    assert all(set(u) == {"id", "email", "role", "is_active"} for u in r.json())


async def test_member_is_403(client, db_session):
    t, me = await _seed(db_session, role="member")
    r = await client.get("/admin/users", headers=_auth(me, t))
    assert r.status_code == 403


async def test_no_token_is_401(client):
    assert (await client.get("/admin/users")).status_code == 401


async def test_inactive_admin_is_401(client, db_session):
    t, me = await _seed(db_session, active=False)
    r = await client.get("/admin/users", headers=_auth(me, t))
    assert r.status_code == 401
