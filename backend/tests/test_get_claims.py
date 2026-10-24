import time
import uuid

import pytest_asyncio
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis

from app.api.deps import get_claims
from app.core.denylist import deny
from app.core.security import Claims, create_access_token, decode_claims

UID, TID = uuid.uuid4(), uuid.uuid4()


def _app(redis):
    app = FastAPI()
    app.state.redis = redis

    @app.get("/who")
    async def who(c: Claims = Depends(get_claims)):
        return {"sub": str(c.user_id), "jti": c.jti}

    return app


def _h(token):
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def client(redis_client):
    async with AsyncClient(transport=ASGITransport(app=_app(redis_client)), base_url="http://t") as c:
        yield c


async def test_valid_token_returns_claims(client):
    t = create_access_token(UID, TID)
    r = await client.get("/who", headers=_h(t))
    assert r.status_code == 200
    assert r.json() == {"sub": str(UID), "jti": decode_claims(t).jti}


async def test_denied_jti_is_401(client, redis_client):
    t = create_access_token(UID, TID)
    c = decode_claims(t)
    await deny(redis_client, c.jti, int(time.time()) + 600)
    assert (await client.get("/who", headers=_h(t))).status_code == 401


async def test_other_token_not_affected_by_deny(client, redis_client):
    a, b = create_access_token(UID, TID), create_access_token(UID, TID)
    await deny(redis_client, decode_claims(a).jti, int(time.time()) + 600)
    assert (await client.get("/who", headers=_h(a))).status_code == 401
    assert (await client.get("/who", headers=_h(b))).status_code == 200


async def test_redis_down_is_503():
    dead = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.3, retry=None)
    async with AsyncClient(transport=ASGITransport(app=_app(dead)), base_url="http://t") as c:
        r = await c.get("/who", headers=_h(create_access_token(UID, TID)))
    assert r.status_code == 503
    await dead.aclose()


async def test_no_token_is_401(client):
    assert (await client.get("/who")).status_code == 401


async def test_garbage_token_is_401(client):
    assert (await client.get("/who", headers=_h("not-a-token"))).status_code == 401


async def test_denied_user_is_401_for_all_their_tokens(client, redis_client):
    from app.core.denylist import deny_user

    a, b = create_access_token(UID, TID), create_access_token(UID, TID)
    assert (await client.get("/who", headers=_h(a))).status_code == 200
    await deny_user(redis_client, UID)
    assert (await client.get("/who", headers=_h(a))).status_code == 401
    assert (await client.get("/who", headers=_h(b))).status_code == 401


async def test_denied_user_does_not_affect_other_users(client, redis_client):
    from app.core.denylist import deny_user

    await deny_user(redis_client, UID)
    other = create_access_token(uuid.uuid4(), TID)
    assert (await client.get("/who", headers=_h(other))).status_code == 200


async def test_allowing_user_again_restores_access(client, redis_client):
    from app.core.denylist import allow_user, deny_user

    t = create_access_token(UID, TID)
    await deny_user(redis_client, UID)
    assert (await client.get("/who", headers=_h(t))).status_code == 401
    await allow_user(redis_client, UID)
    assert (await client.get("/who", headers=_h(t))).status_code == 200


@pytest_asyncio.fixture
async def cookie_client(redis_client):
    app = _app(redis_client)

    @app.post("/act")
    async def act(c: Claims = Depends(get_claims)):
        return {"sub": str(c.user_id)}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c


def _cookies(token, csrf="csrf-value-123"):
    return {"Cookie": f"access_token={token}; csrf_token={csrf}"}


async def test_cookie_get_needs_no_csrf(cookie_client):
    t = create_access_token(UID, TID)
    r = await cookie_client.get("/who", headers=_cookies(t))
    assert r.status_code == 200


async def test_cookie_post_without_csrf_header_is_403(cookie_client):
    t = create_access_token(UID, TID)
    r = await cookie_client.post("/act", headers=_cookies(t))
    assert r.status_code == 403


async def test_cookie_post_with_wrong_csrf_header_is_403(cookie_client):
    t = create_access_token(UID, TID)
    r = await cookie_client.post("/act", headers={**_cookies(t), "X-CSRF-Token": "other"})
    assert r.status_code == 403


async def test_cookie_post_with_matching_csrf_is_200(cookie_client):
    t = create_access_token(UID, TID)
    r = await cookie_client.post("/act", headers={**_cookies(t), "X-CSRF-Token": "csrf-value-123"})
    assert r.status_code == 200


async def test_bearer_post_needs_no_csrf(cookie_client):
    t = create_access_token(UID, TID)
    assert (await cookie_client.post("/act", headers=_h(t))).status_code == 200


async def test_bearer_wins_over_cookie(cookie_client):
    good = create_access_token(UID, TID)
    r = await cookie_client.get("/who", headers={**_h(good), **_cookies("garbage")})
    assert r.status_code == 200


async def test_missing_cookie_is_401(cookie_client):
    assert (await cookie_client.get("/who")).status_code == 401
    assert (await cookie_client.get("/who", headers={"Cookie": "access_token="})).status_code == 401


async def test_cookie_token_is_checked_against_denylist(cookie_client, redis_client):
    from app.core.denylist import deny_user

    t = create_access_token(UID, TID)
    await deny_user(redis_client, UID)
    r = await cookie_client.get("/who", headers=_cookies(t))
    assert r.status_code == 401
