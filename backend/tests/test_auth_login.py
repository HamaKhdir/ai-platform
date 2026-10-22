import pytest
import pytest_asyncio
from argon2 import PasswordHasher
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import Session

from app.api.auth import router
from app.api.deps import get_session_factory
from app.core.security import decode_access_token, hash_password
from app.models import Tenant, User

PW = "not-a-real-password"


@pytest_asyncio.fixture
async def client(db_engine):
    maker = async_sessionmaker(
        db_engine, expire_on_commit=False, info={"as_runtime": True}
    )

    @event.listens_for(Session, "after_begin")
    def _as_runtime(session, transaction, connection):
        if session.info.get("as_runtime"):
            connection.exec_driver_sql("SET LOCAL ROLE app_runtime")

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_session_factory] = lambda: maker
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://t"
        ) as c:
            yield c
    finally:
        event.remove(Session, "after_begin", _as_runtime)


async def _seed(db_session, pw_hash=None, active=True):
    t1, t2 = Tenant(name="One", slug="one"), Tenant(name="Two", slug="two")
    db_session.add_all([t1, t2])
    await db_session.flush()
    u1 = User(
        tenant_id=t1.id, email="a@x.com", is_active=active,
        password_hash=pw_hash or hash_password(PW),
    )
    u2 = User(tenant_id=t2.id, email="b@x.com", password_hash=hash_password(PW))
    db_session.add_all([u1, u2])
    await db_session.commit()
    return t1, t2, u1


def _body(slug="one", email="a@x.com", password=PW):
    return {"slug": slug, "email": email, "password": password}


async def test_login_success_returns_token_for_right_tenant(client, db_session):
    t1, _, u1 = await _seed(db_session)
    r = await client.post("/auth/login", json=_body())
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"
    assert decode_access_token(r.json()["access_token"]) == (u1.id, t1.id)


async def test_wrong_password_is_401(client, db_session):
    await _seed(db_session)
    r = await client.post("/auth/login", json=_body(password="wrong"))
    assert r.status_code == 401
    assert r.json()["detail"] == "invalid credentials"


async def test_unknown_email_is_401(client, db_session):
    await _seed(db_session)
    r = await client.post("/auth/login", json=_body(email="nobody@x.com"))
    assert r.status_code == 401
    assert r.json()["detail"] == "invalid credentials"


async def test_unknown_tenant_is_401(client, db_session):
    await _seed(db_session)
    r = await client.post("/auth/login", json=_body(slug="nope"))
    assert r.status_code == 401
    assert r.json()["detail"] == "invalid credentials"


async def test_same_email_other_tenant_cannot_login(client, db_session):
    await _seed(db_session)
    r = await client.post("/auth/login", json=_body(slug="two", email="a@x.com"))
    assert r.status_code == 401


async def test_inactive_user_is_401(client, db_session):
    await _seed(db_session, active=False)
    r = await client.post("/auth/login", json=_body())
    assert r.status_code == 401


async def test_email_is_case_insensitive(client, db_session):
    await _seed(db_session)
    r = await client.post("/auth/login", json=_body(email=" A@X.com "))
    assert r.status_code == 200


async def test_weak_hash_is_rehashed_on_login(client, db_session):
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PW)
    _, _, u1 = await _seed(db_session, pw_hash=weak)
    r = await client.post("/auth/login", json=_body())
    assert r.status_code == 200
    new = (
        await db_session.execute(
            text("SELECT password_hash FROM users WHERE id = :i"), {"i": u1.id}
        )
    ).scalar_one()
    assert new != weak
    assert (await client.post("/auth/login", json=_body())).status_code == 200
