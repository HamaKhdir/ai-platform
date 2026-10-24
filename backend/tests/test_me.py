import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import Session

from app.api.deps import get_session_factory
from app.api.me import router
from app.core.security import create_access_token, hash_password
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
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://t"
        ) as c:
            yield c
    finally:
        event.remove(Session, "after_begin", _as_runtime)


async def _seed(db_session, active=True, role="member"):
    t1, t2 = Tenant(name="One", slug="one"), Tenant(name="Two", slug="two")
    db_session.add_all([t1, t2])
    await db_session.flush()
    u1 = User(
        tenant_id=t1.id, email="a@x.com", is_active=active, role=role,
        password_hash=hash_password("not-a-real-password"),
    )
    u2 = User(tenant_id=t2.id, email="b@x.com", password_hash="h")
    db_session.add_all([u1, u2])
    await db_session.commit()
    return t1, t2, u1


def _auth(user_id, tenant_id):
    return {"Authorization": f"Bearer {create_access_token(user_id, tenant_id)}"}


async def test_me_returns_current_user(client, db_session):
    t1, _, u1 = await _seed(db_session)
    r = await client.get("/me", headers=_auth(u1.id, t1.id))
    assert r.status_code == 200
    assert r.json() == {"id": str(u1.id), "email": "a@x.com", "role": "member", "is_active": True}


async def test_me_never_exposes_password_hash(client, db_session):
    t1, _, u1 = await _seed(db_session)
    r = await client.get("/me", headers=_auth(u1.id, t1.id))
    assert set(r.json()) == {"id", "email", "role", "is_active"}
    assert "argon2" not in r.text


async def test_me_without_token_is_401(client):
    assert (await client.get("/me")).status_code == 401


async def test_me_with_garbage_token_is_401(client):
    r = await client.get("/me", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


async def test_me_with_other_tenant_token_is_401(client, db_session):
    _, t2, u1 = await _seed(db_session)
    r = await client.get("/me", headers=_auth(u1.id, t2.id))
    assert r.status_code == 401


async def test_me_inactive_user_is_401(client, db_session):
    t1, _, u1 = await _seed(db_session, active=False)
    r = await client.get("/me", headers=_auth(u1.id, t1.id))
    assert r.status_code == 401


async def test_me_returns_admin_role(client, db_session):
    t1, _, u1 = await _seed(db_session, role="admin")
    r = await client.get("/me", headers=_auth(u1.id, t1.id))
    assert r.json()["role"] == "admin"
