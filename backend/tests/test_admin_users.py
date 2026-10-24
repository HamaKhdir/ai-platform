import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import Session

from app.api.admin import router
from app.api.deps import get_admin_users_limiter, get_session_factory
from app.core.rate_limit import RateLimiter
from app.core.security import create_access_token, hash_password
from app.models import Tenant, User

PW = "a-long-enough-password"


@pytest_asyncio.fixture
async def app_client(db_engine, redis_client):
    maker = async_sessionmaker(db_engine, expire_on_commit=False, info={"as_runtime": True})

    @event.listens_for(Session, "after_begin")
    def _as_runtime(session, transaction, connection):
        if session.info.get("as_runtime"):
            connection.exec_driver_sql("SET LOCAL ROLE app_runtime")

    app = FastAPI()
    app.state.redis = redis_client
    app.include_router(router)
    app.dependency_overrides[get_session_factory] = lambda: maker
    app.dependency_overrides[get_admin_users_limiter] = (
        lambda: RateLimiter(redis_client, "admin_users", ip_limit=1000, pair_limit=20)
    )
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            yield app, c
    finally:
        event.remove(Session, "after_begin", _as_runtime)


async def seed(s, role="admin"):
    t1, t2 = Tenant(name="One", slug="one"), Tenant(name="Two", slug="two")
    s.add_all([t1, t2])
    await s.flush()
    me = User(tenant_id=t1.id, email="a@x.com", password_hash=hash_password(PW), role=role)
    other = User(tenant_id=t2.id, email="o@x.com", password_hash="h", role="admin")
    s.add_all([me, other])
    await s.commit()
    return t1, me, other


def auth(u, t):
    return {"Authorization": f"Bearer {create_access_token(u.id, t.id)}"}


async def count(s):
    return (await s.execute(text("SELECT count(*) FROM users"))).scalar_one()


async def test_admin_creates_member(app_client, db_session):
    _, c = app_client
    t, me, _ = await seed(db_session)
    body = {"email": "New@X.com", "password": PW}
    r = await c.post("/admin/users", json=body, headers=auth(me, t))
    assert r.status_code == 201
    j = r.json()
    assert (j["email"], j["role"]) == ("new@x.com", "member")
    assert set(j) == {"id", "email", "role", "is_active"}


async def test_member_cannot_create(app_client, db_session):
    _, c = app_client
    t, me, _ = await seed(db_session, role="member")
    r = await c.post("/admin/users", json={"email": "n@x.com", "password": PW}, headers=auth(me, t))
    assert r.status_code == 403
    assert await count(db_session) == 2


async def test_duplicate_email_is_409(app_client, db_session):
    _, c = app_client
    t, me, _ = await seed(db_session)
    r = await c.post("/admin/users", json={"email": "A@x.com", "password": PW}, headers=auth(me, t))
    assert r.status_code == 409


async def test_weak_password_and_bad_role_are_422(app_client, db_session):
    _, c = app_client
    t, me, _ = await seed(db_session)
    r = await c.post("/admin/users", json={"email": "n@x.com", "password": "short"}, headers=auth(me, t))
    assert r.status_code == 422
    r = await c.post("/admin/users", json={"email": "n@x.com", "password": PW, "role": "root"},
                     headers=auth(me, t))
    assert r.status_code == 422


async def test_21st_create_is_429(app_client, db_session):
    _, c = app_client
    t, me, _ = await seed(db_session)
    for i in range(20):
        r = await c.post("/admin/users", json={"email": f"u{i}@x.com", "password": PW},
                         headers=auth(me, t))
        assert r.status_code == 201
    r = await c.post("/admin/users", json={"email": "z@x.com", "password": PW}, headers=auth(me, t))
    assert r.status_code == 429


async def _make_member(c, t, me):
    r = await c.post("/admin/users", json={"email": "m@x.com", "password": PW}, headers=auth(me, t))
    return r.json()["id"]


async def test_admin_promotes_member(app_client, db_session):
    _, c = app_client
    t, me, _ = await seed(db_session)
    uid = await _make_member(c, t, me)
    r = await c.patch(f"/admin/users/{uid}", json={"role": "admin"}, headers=auth(me, t))
    assert r.status_code == 200 and r.json()["role"] == "admin"


async def test_last_admin_cannot_demote_self_is_409(app_client, db_session):
    _, c = app_client
    t, me, _ = await seed(db_session)
    r = await c.patch(f"/admin/users/{me.id}", json={"role": "member"}, headers=auth(me, t))
    assert r.status_code == 409


async def test_other_tenant_user_is_404(app_client, db_session):
    _, c = app_client
    t, me, other = await seed(db_session)
    r = await c.patch(f"/admin/users/{other.id}", json={"is_active": False}, headers=auth(me, t))
    assert r.status_code == 404


async def test_member_cannot_patch(app_client, db_session):
    _, c = app_client
    t, me, _ = await seed(db_session, role="member")
    r = await c.patch(f"/admin/users/{me.id}", json={"role": "admin"}, headers=auth(me, t))
    assert r.status_code == 403


async def test_redis_down_blocks_create_with_503(app_client, db_session):
    from redis.asyncio import Redis

    app, c = app_client
    t, me, _ = await seed(db_session)
    dead = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.3, retry=None)
    app.dependency_overrides[get_admin_users_limiter] = (
        lambda: RateLimiter(dead, "admin_users", ip_limit=1000, pair_limit=20)
    )
    h = auth(me, t)
    r = await c.post("/admin/users", json={"email": "n@x.com", "password": PW}, headers=h)
    assert r.status_code == 503
    await dead.aclose()


async def test_deactivated_user_loses_access_and_can_be_restored(app_client, db_session):
    from app.core.denylist import is_user_denied

    app, c = app_client
    t, me, _ = await seed(db_session)
    uid = await _make_member(c, t, me)
    r = await c.patch(f"/admin/users/{uid}", json={"is_active": False}, headers=auth(me, t))
    assert r.status_code == 200
    import uuid as _uuid
    assert await is_user_denied(app.state.redis, _uuid.UUID(uid)) is True
    r = await c.patch(f"/admin/users/{uid}", json={"is_active": True}, headers=auth(me, t))
    assert r.status_code == 200
    assert await is_user_denied(app.state.redis, _uuid.UUID(uid)) is False


async def test_redis_down_on_patch_is_503_and_db_unchanged(app_client, db_session):
    from redis.asyncio import Redis

    app, c = app_client
    t, me, _ = await seed(db_session)
    uid = await _make_member(c, t, me)
    live = app.state.redis
    dead = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.3, retry=None)
    h = auth(me, t)
    try:
        # get_claims must still pass, so only the PATCH-time redis is dead
        from app.api import admin as admin_mod
        orig = admin_mod.deny_user

        async def failing(_client, user_id, *a, **k):
            return await orig(dead, user_id)

        admin_mod.deny_user = failing
        r = await c.patch(f"/admin/users/{uid}", json={"is_active": False}, headers=h)
    finally:
        admin_mod.deny_user = orig
        await dead.aclose()
        app.state.redis = live
    assert r.status_code == 503
    q = text("SELECT is_active FROM users WHERE email = 'm@x.com'")
    assert (await db_session.execute(q)).scalar_one() is True


async def test_patch_limit_is_429(app_client, db_session):
    from app.api.deps import get_admin_patch_limiter

    app, c = app_client
    t, me, _ = await seed(db_session)
    uid = await _make_member(c, t, me)
    app.dependency_overrides[get_admin_patch_limiter] = (
        lambda: RateLimiter(app.state.redis, "admin_patch", ip_limit=1000, pair_limit=3)
    )
    h = auth(me, t)
    for _ in range(3):
        assert (await c.patch(f"/admin/users/{uid}", json={"role": "member"}, headers=h)).status_code == 200
    r = await c.patch(f"/admin/users/{uid}", json={"role": "member"}, headers=h)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0


async def test_patch_redis_down_is_503(app_client, db_session):
    from redis.asyncio import Redis

    from app.api.deps import get_admin_patch_limiter

    app, c = app_client
    t, me, _ = await seed(db_session)
    uid = await _make_member(c, t, me)
    dead = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.3, retry=None)
    app.dependency_overrides[get_admin_patch_limiter] = (
        lambda: RateLimiter(dead, "admin_patch", ip_limit=1000, pair_limit=120)
    )
    r = await c.patch(f"/admin/users/{uid}", json={"role": "member"}, headers=auth(me, t))
    assert r.status_code == 503
    await dead.aclose()


def test_patch_limiter_has_expected_limits():
    from types import SimpleNamespace

    from app.api.deps import get_admin_patch_limiter

    req = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(redis=object())))
    lim = get_admin_patch_limiter(req)
    assert (lim._name, lim._pair_limit, lim._ip_limit) == ("admin_patch", 120, 1000)
