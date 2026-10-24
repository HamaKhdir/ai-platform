import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import Session

from app.api.deps import get_documents_limiter, get_session_factory
from app.api.documents import MAX_CHARS, router
from app.core.embedding import EmbeddingError, FakeEmbedder
from app.core.rate_limit import RateLimiter
from app.core.security import create_access_token
from app.models import Tenant, User


class FailingEmbedder:
    model_name = "failing"

    async def embed(self, texts):
        raise EmbeddingError("provider down")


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
    app.state.embedder = FakeEmbedder()
    app.dependency_overrides[get_session_factory] = lambda: maker
    app.dependency_overrides[get_documents_limiter] = (
        lambda: RateLimiter(redis_client, "documents", ip_limit=1000, pair_limit=10)
    )
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            yield app, c
    finally:
        event.remove(Session, "after_begin", _as_runtime)


async def seed(s, role="admin"):
    t1, t2 = Tenant(name="One", slug="one"), Tenant(name="Two", slug="two")
    s.add_all([t1, t2])
    await s.flush()
    u = User(tenant_id=t1.id, email="a@x.com", password_hash="h", role=role)
    s.add(u)
    await s.commit()
    return t1, t2, u


def auth(u, t):
    return {"Authorization": f"Bearer {create_access_token(u.id, t.id)}"}


BODY = {"title": "T", "text": "Hello world. " * 20}


async def _counts(s):
    d = (await s.execute(text("SELECT count(*) FROM documents"))).scalar_one()
    c = (await s.execute(text("SELECT count(*) FROM chunks"))).scalar_one()
    return d, c


async def test_admin_creates_document(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session)
    r = await c.post("/documents", json=BODY, headers=auth(u, t1))
    assert r.status_code == 201
    d, ch = await _counts(db_session)
    assert d == 1 and ch >= 1


async def test_member_is_403(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session, role="member")
    r = await c.post("/documents", json=BODY, headers=auth(u, t1))
    assert r.status_code == 403
    assert await _counts(db_session) == (0, 0)


async def test_no_token_is_401(app_client):
    _, c = app_client
    assert (await c.post("/documents", json=BODY)).status_code == 401


async def test_too_long_text_is_422(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session)
    big = {"title": "T", "text": "x" * (MAX_CHARS + 1)}
    assert (await c.post("/documents", json=big, headers=auth(u, t1))).status_code == 422


async def test_embedding_failure_is_502_and_writes_nothing(app_client, db_session):
    app, c = app_client
    app.state.embedder = FailingEmbedder()
    t1, _, u = await seed(db_session)
    r = await c.post("/documents", json=BODY, headers=auth(u, t1))
    assert r.status_code == 502
    assert await _counts(db_session) == (0, 0)


async def test_tenant_comes_from_token(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session)
    await c.post("/documents", json=BODY, headers=auth(u, t1))
    q = text("SELECT tenant_id FROM documents")
    assert (await db_session.execute(q)).scalar_one() == t1.id


async def test_eleventh_upload_is_429(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session)
    for _ in range(10):
        assert (await c.post("/documents", json=BODY, headers=auth(u, t1))).status_code == 201
    r = await c.post("/documents", json=BODY, headers=auth(u, t1))
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0


async def test_redis_down_is_503_and_embeds_nothing(app_client, db_session):
    from redis.asyncio import Redis

    app, c = app_client
    calls = []

    class Spy(FakeEmbedder):
        async def embed(self, texts):
            calls.append(1)
            return await super().embed(texts)

    app.state.embedder = Spy()
    dead = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.3, retry=None)
    app.dependency_overrides[get_documents_limiter] = (
        lambda: RateLimiter(dead, "documents", ip_limit=1000, pair_limit=10)
    )
    t1, _, u = await seed(db_session)
    r = await c.post("/documents", json=BODY, headers=auth(u, t1))
    assert r.status_code == 503
    assert calls == []
    await dead.aclose()


def test_documents_limiter_in_deps_has_expected_limits():
    from types import SimpleNamespace

    req = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(redis=object())))
    lim = get_documents_limiter(req)
    assert (lim._name, lim._pair_limit, lim._ip_limit) == ("documents", 10, 1000)
