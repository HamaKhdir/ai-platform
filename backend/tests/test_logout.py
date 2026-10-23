import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import Session

from app.api.deps import get_refresh_limiter, get_session_factory
from app.api.logout import router as logout_router
from app.api.token_refresh import router as refresh_router
from app.core.rate_limit import RateLimiter
from tests.test_token_refresh import _seed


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
    app.include_router(logout_router)
    app.include_router(refresh_router)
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


async def _logout(client, raw):
    return await client.post("/auth/logout", json={"refresh_token": raw})


async def test_logout_revokes_family(client, db_session):
    _, _, raw = await _seed(db_session)
    assert (await _logout(client, raw)).status_code == 204
    r = await client.post("/auth/refresh", json={"refresh_token": raw})
    assert r.status_code == 401


async def test_logout_unknown_token_is_204(client, db_session):
    await _seed(db_session)
    assert (await _logout(client, "nope")).status_code == 204


async def test_logout_is_idempotent(client, db_session):
    _, _, raw = await _seed(db_session)
    assert (await _logout(client, raw)).status_code == 204
    assert (await _logout(client, raw)).status_code == 204


async def test_logout_rate_limited_after_60(client, db_session):
    await _seed(db_session)
    for _ in range(60):
        assert (await _logout(client, "nope")).status_code == 204
    r = await _logout(client, "nope")
    assert r.status_code == 429
    assert 0 < int(r.headers["Retry-After"]) <= 900


async def test_logout_redis_down_is_503(client, db_session):
    from redis.asyncio import Redis

    _, _, raw = await _seed(db_session)
    dead = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.3, retry=None)
    app = client._transport.app
    app.dependency_overrides[get_refresh_limiter] = (
        lambda: RateLimiter(dead, "refresh", ip_limit=60)
    )
    assert (await _logout(client, raw)).status_code == 503
    await dead.aclose()
