import pytest_asyncio
from argon2 import PasswordHasher
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import Session

from app.api.auth import router
from app.api.deps import get_limiter, get_refresh_limiter, get_session_factory
from app.api.token_refresh import router as refresh_router
from app.core.rate_limit import LoginLimiter, RateLimiter
from app.core.security import decode_access_token, hash_password
from app.models import Tenant, User

PW = "not-a-real-password"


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
    app.include_router(refresh_router)
    app.dependency_overrides[get_session_factory] = lambda: maker
    app.dependency_overrides[get_limiter] = lambda: LoginLimiter(redis_client)
    app.dependency_overrides[get_refresh_limiter] = (
        lambda: RateLimiter(redis_client, "refresh", ip_limit=60)
    )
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


# ---- rate limiting ----
from redis.asyncio import Redis  # noqa: E402

from app.core.rate_limit import PAIR_LIMIT  # noqa: E402


async def _bad(client, n, **kw):
    codes = []
    for _ in range(n):
        codes.append((await client.post("/auth/login", json=_body(password="wrong", **kw))).status_code)
    return codes


async def test_sixth_attempt_is_429_with_retry_after(client, db_session):
    await _seed(db_session)
    assert await _bad(client, PAIR_LIMIT) == [401] * PAIR_LIMIT
    r = await client.post("/auth/login", json=_body(password="wrong"))
    assert r.status_code == 429
    assert 0 < int(r.headers["Retry-After"]) <= 900


async def test_blocked_even_with_correct_password(client, db_session):
    await _seed(db_session)
    await _bad(client, PAIR_LIMIT)
    assert (await client.post("/auth/login", json=_body())).status_code == 429


async def test_success_resets_pair_counter(client, db_session):
    await _seed(db_session)
    await _bad(client, PAIR_LIMIT - 1)
    assert (await client.post("/auth/login", json=_body())).status_code == 200
    assert await _bad(client, PAIR_LIMIT - 1) == [401] * (PAIR_LIMIT - 1)


async def test_other_account_not_blocked(client, db_session):
    await _seed(db_session)
    await _bad(client, PAIR_LIMIT)
    r = await client.post("/auth/login", json=_body(slug="two", email="b@x.com"))
    assert r.status_code == 200


async def test_redis_down_is_503(client, db_session):
    from app.api.deps import get_limiter
    from app.core.rate_limit import LoginLimiter

    await _seed(db_session)
    dead = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.3, retry=None)
    client._transport.app.dependency_overrides[get_limiter] = lambda: LoginLimiter(dead)
    r = await client.post("/auth/login", json=_body())
    assert r.status_code == 503
    await dead.aclose()


async def test_success_does_not_count_as_failure(client, db_session, redis_client):
    await _seed(db_session)
    assert (await client.post("/auth/login", json=_body())).status_code == 200
    keys = [k async for k in redis_client.scan_iter("rl:login:*")]
    assert all(b"ip:" in k for k in keys)


async def test_redis_down_blocks_before_password_check(client, db_session, monkeypatch):
    from app.api import auth as auth_module
    from app.api.deps import get_limiter
    from app.core.rate_limit import LoginLimiter

    await _seed(db_session)
    called = []
    monkeypatch.setattr(
        auth_module, "verify_password", lambda *a, **k: called.append(1) or True
    )
    dead = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.3, retry=None)
    client._transport.app.dependency_overrides[get_limiter] = lambda: LoginLimiter(dead)
    r = await client.post("/auth/login", json=_body())
    assert r.status_code == 503
    assert called == []
    await dead.aclose()


async def test_concurrent_attempts_are_capped(client, db_session, monkeypatch):
    import asyncio

    from app.api import auth as auth_module

    await _seed(db_session)
    calls = []
    real = auth_module.verify_password

    def counting(*a, **k):
        calls.append(1)
        return real(*a, **k)

    monkeypatch.setattr(auth_module, "verify_password", counting)
    rs = await asyncio.gather(
        *[client.post("/auth/login", json=_body(password="wrong")) for _ in range(30)]
    )
    codes = [r.status_code for r in rs]
    assert codes.count(401) <= PAIR_LIMIT
    assert codes.count(429) >= 30 - PAIR_LIMIT
    assert len(calls) <= PAIR_LIMIT


async def test_login_returns_refresh_token(client, db_session):
    await _seed(db_session)
    r = await client.post("/auth/login", json=_body())
    assert r.status_code == 200
    assert r.json()["refresh_token"]


async def test_login_refresh_token_works_with_refresh_endpoint(client, db_session):
    t1, _, u1 = await _seed(db_session)
    raw = (await client.post("/auth/login", json=_body())).json()["refresh_token"]
    r = await client.post("/auth/refresh", json={"refresh_token": raw})
    assert r.status_code == 200
    assert decode_access_token(r.json()["access_token"]) == (u1.id, t1.id)
    assert r.json()["refresh_token"] != raw


async def test_failed_login_issues_no_refresh_token(client, db_session):
    await _seed(db_session)
    r = await client.post("/auth/login", json=_body(password="wrong"))
    assert r.status_code == 401
    n = (await db_session.execute(text("SELECT count(*) FROM refresh_tokens"))).scalar_one()
    assert n == 0


def _set_cookies(r):
    return {h.split("=", 1)[0]: h.lower() for h in r.headers.get_list("set-cookie")}


async def test_login_sets_three_auth_cookies(client, db_session):
    await _seed(db_session)
    r = await client.post("/auth/login", json=_body())
    c = _set_cookies(r)
    assert set(c) == {"access_token", "refresh_token", "csrf_token"}
    assert "httponly" in c["access_token"] and "httponly" in c["refresh_token"]
    assert "httponly" not in c["csrf_token"]
    assert all("samesite=strict" in v for v in c.values())


async def test_login_body_still_has_tokens(client, db_session):
    await _seed(db_session)
    j = (await client.post("/auth/login", json=_body())).json()
    assert j["access_token"] and j["refresh_token"]


async def test_cookie_value_matches_body(client, db_session):
    await _seed(db_session)
    r = await client.post("/auth/login", json=_body())
    j = r.json()
    c = _set_cookies(r)
    assert c["access_token"].startswith(f"access_token={j['access_token']}".lower())
    assert c["refresh_token"].startswith(f"refresh_token={j['refresh_token']}".lower())


async def test_failed_login_sets_no_cookies(client, db_session):
    await _seed(db_session)
    r = await client.post("/auth/login", json=_body(password="wrong-password-123"))
    assert r.status_code == 401
    assert r.headers.get_list("set-cookie") == []


async def test_login_body_has_no_tokens_when_flag_is_off(client, db_session, monkeypatch):
    from app.api import auth as auth_module
    from app.core.config import get_settings

    real = get_settings()

    class Off:
        login_returns_tokens = False

        def __getattr__(self, name):
            return getattr(real, name)

    monkeypatch.setattr(auth_module, "get_settings", lambda: Off())
    await _seed(db_session)
    r = await client.post("/auth/login", json=_body())
    assert r.status_code == 200
    assert "access_token" not in r.json() and "refresh_token" not in r.json()
    assert set(_set_cookies(r)) == {"access_token", "refresh_token", "csrf_token"}
