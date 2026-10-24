import uuid
from datetime import timedelta

import pytest_asyncio
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session

from app.api.deps import get_session_factory, get_tenant_session
from app.core.security import create_access_token
from app.models import Tenant, User


@pytest_asyncio.fixture
async def client(db_engine, redis_client):
    maker = async_sessionmaker(db_engine, expire_on_commit=False, info={"as_runtime": True})

    @event.listens_for(Session, "after_begin")
    def _as_runtime(session, transaction, connection):
        if session.info.get("as_runtime"):
            connection.exec_driver_sql("SET LOCAL ROLE app_runtime")

    app = FastAPI()
    app.state.redis = redis_client

    @app.get("/emails")
    async def emails(s: AsyncSession = Depends(get_tenant_session)):
        rows = (await s.execute(text("SELECT email FROM users ORDER BY email"))).all()
        return [r[0] for r in rows]

    app.dependency_overrides[get_session_factory] = lambda: maker
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            yield c
    finally:
        event.remove(Session, "after_begin", _as_runtime)


async def _seed(db_session):
    t1, t2 = Tenant(name="One", slug="one"), Tenant(name="Two", slug="two")
    db_session.add_all([t1, t2])
    await db_session.flush()
    db_session.add_all(
        [
            User(tenant_id=t1.id, email="a@x.com", password_hash="h"),
            User(tenant_id=t2.id, email="b@x.com", password_hash="h"),
        ]
    )
    await db_session.commit()
    return t1, t2


def _auth(tenant_id, **kw):
    return {"Authorization": f"Bearer {create_access_token(uuid.uuid4(), tenant_id, **kw)}"}


async def test_no_token_is_401(client):
    assert (await client.get("/emails")).status_code == 401


async def test_garbage_token_is_401(client):
    r = await client.get("/emails", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


async def test_expired_token_is_401(client, db_session):
    t1, _ = await _seed(db_session)
    r = await client.get("/emails", headers=_auth(t1.id, expires_in=timedelta(seconds=-5)))
    assert r.status_code == 401


async def test_each_tenant_sees_only_its_own_users(client, db_session):
    t1, t2 = await _seed(db_session)
    assert (await client.get("/emails", headers=_auth(t1.id))).json() == ["a@x.com"]
    assert (await client.get("/emails", headers=_auth(t2.id))).json() == ["b@x.com"]


async def test_unknown_tenant_sees_nothing(client, db_session):
    await _seed(db_session)
    r = await client.get("/emails", headers=_auth(uuid.uuid4()))
    assert r.status_code == 200
    assert r.json() == []
