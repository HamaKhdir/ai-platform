import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import Session

from app.api.deps import get_refresh_limiter, get_session_factory
from app.api.token_refresh import router
from app.core.rate_limit import RateLimiter
from app.core.refresh import issue
from app.core.security import decode_access_token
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
    app.include_router(router)
    app.dependency_overrides[get_session_factory] = lambda: maker
    app.dependency_overrides[get_refresh_limiter] = (
        lambda: RateLimiter(redis_client, "refresh", ip_limit=60)
    )
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            yield c
    finally:
        event.remove(Session, "after_begin", _as_runtime)


async def _seed(s):
    t = Tenant(name="One", slug="one")
    s.add(t)
    await s.flush()
    u = User(tenant_id=t.id, email="a@x.com", password_hash="h")
    s.add(u)
    await s.flush()
    await s.execute(text("SET LOCAL ROLE app_runtime"))
    q = text("SELECT set_config('app.current_tenant', :t, true)")
    await s.execute(q, {"t": str(t.id)})
    raw = await issue(s, u.id, t.id)
    await s.execute(text("RESET ROLE"))
    await s.commit()
    return t, u, raw


async def _post(client, raw):
    return await client.post("/auth/refresh", json={"refresh_token": raw})


async def test_refresh_returns_new_pair(client, db_session):
    t, u, raw = await _seed(db_session)
    r = await _post(client, raw)
    assert r.status_code == 200
    body = r.json()
    assert decode_access_token(body["access_token"]) == (u.id, t.id)
    assert body["refresh_token"] != raw


async def test_old_token_reuse_is_401_and_revokes_family(client, db_session):
    _, _, raw = await _seed(db_session)
    new = (await _post(client, raw)).json()["refresh_token"]
    assert (await _post(client, raw)).status_code == 401
    assert (await _post(client, new)).status_code == 401


async def test_unknown_token_is_401(client, db_session):
    await _seed(db_session)
    assert (await _post(client, "nope")).status_code == 401


async def test_expired_token_is_401(client, db_session):
    _, _, raw = await _seed(db_session)
    await db_session.execute(
        text("UPDATE refresh_tokens SET expires_at = now() - interval '1 day'"))
    await db_session.commit()
    assert (await _post(client, raw)).status_code == 401


async def test_refresh_rate_limited_after_60(client, db_session):
    await _seed(db_session)
    for _ in range(60):
        assert (await _post(client, "nope")).status_code == 401
    r = await _post(client, "nope")
    assert r.status_code == 429
    assert 0 < int(r.headers["Retry-After"]) <= 900


async def test_refresh_redis_down_is_503(client, db_session):
    from redis.asyncio import Redis

    from app.api.deps import get_refresh_limiter

    _, _, raw = await _seed(db_session)
    dead = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.3, retry=None)
    app = client._transport.app
    app.dependency_overrides[get_refresh_limiter] = (
        lambda: RateLimiter(dead, "refresh", ip_limit=60)
    )
    assert (await _post(client, raw)).status_code == 503
    await dead.aclose()


async def test_rate_limiter_without_pair_limit_ignores_email(redis_client):
    lim = RateLimiter(redis_client, "t", ip_limit=1000)
    for i in range(200):
        await lim.reserve("s", f"u{i}@x.com", "9.9.9.9")
    keys = [k.decode() async for k in redis_client.scan_iter("rl:t:*")]
    assert keys == ["rl:t:ip:9.9.9.9"]


def test_refresh_limiter_in_deps_uses_limit_60():
    from types import SimpleNamespace

    from app.api.deps import get_refresh_limiter

    req = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(redis=object())))
    lim = get_refresh_limiter(req)
    assert lim._ip_limit == 60
    assert lim._pair_limit is None
    assert lim._name == "refresh"


def _ck(raw, csrf="csrf-123"):
    return {"Cookie": f"refresh_token={raw}; csrf_token={csrf}"}


async def test_cookie_refresh_rotates_and_sets_new_cookies(client, db_session):
    _, _, raw = await _seed(db_session)
    r = await client.post("/auth/refresh", json={},
                          headers={**_ck(raw), "X-CSRF-Token": "csrf-123"})
    assert r.status_code == 200
    names = {h.split("=", 1)[0] for h in r.headers.get_list("set-cookie")}
    assert names == {"access_token", "refresh_token", "csrf_token"}
    assert r.json()["refresh_token"] != raw


async def test_cookie_refresh_without_csrf_header_is_403(client, db_session):
    _, _, raw = await _seed(db_session)
    r = await client.post("/auth/refresh", json={}, headers=_ck(raw))
    assert r.status_code == 403


async def test_cookie_refresh_with_wrong_csrf_is_403(client, db_session):
    _, _, raw = await _seed(db_session)
    r = await client.post("/auth/refresh", json={},
                          headers={**_ck(raw), "X-CSRF-Token": "nope"})
    assert r.status_code == 403


async def test_body_refresh_needs_no_csrf_and_sets_no_cookies(client, db_session):
    _, _, raw = await _seed(db_session)
    r = await _post(client, raw)
    assert r.status_code == 200
    assert r.headers.get_list("set-cookie") == []


async def test_cookie_refresh_with_bad_token_is_401_and_clears_cookies(client, db_session):
    await _seed(db_session)
    r = await client.post("/auth/refresh", json={},
                          headers={**_ck("not-a-real-token"), "X-CSRF-Token": "csrf-123"})
    assert r.status_code == 401
    cleared = [h.lower() for h in r.headers.get_list("set-cookie")]
    assert any(h.startswith("refresh_token=") and "max-age=0" in h for h in cleared)


async def test_no_token_anywhere_is_401(client, db_session):
    await _seed(db_session)
    assert (await client.post("/auth/refresh", json={})).status_code == 401
