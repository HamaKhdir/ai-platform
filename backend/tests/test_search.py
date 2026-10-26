import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import Session

from app.api.deps import get_search_limiter, get_session_factory
from app.api.search import router
from app.core.embedding import EmbeddingError, FakeEmbedder
from app.core.rate_limit import RateLimiter
from app.core.security import create_access_token
from app.models import Chunk, Document, Tenant, User


class FailingEmbedder:
    model_name = "failing"

    async def embed(self, texts):
        raise EmbeddingError("down")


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
    app.dependency_overrides[get_search_limiter] = (
        lambda: RateLimiter(redis_client, "search", ip_limit=1000, pair_limit=60)
    )
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            yield app, c
    finally:
        event.remove(Session, "after_begin", _as_runtime)


async def seed(s, n1=3, n2=0):
    t1, t2 = Tenant(name="One", slug="one"), Tenant(name="Two", slug="two")
    s.add_all([t1, t2])
    await s.flush()
    u = User(tenant_id=t1.id, email="a@x.com", password_hash="h")
    s.add(u)
    d1, d2 = Document(tenant_id=t1.id, title="d1"), Document(tenant_id=t2.id, title="d2")
    s.add_all([d1, d2])
    await s.flush()
    fake = FakeEmbedder()
    for tid, did, n, tag in ((t1.id, d1.id, n1, "one"), (t2.id, d2.id, n2, "two")):
        texts = [f"{tag} text {i}" for i in range(n)]
        vecs = await fake.embed(texts) if texts else []
        for i, (tx, v) in enumerate(zip(texts, vecs, strict=True)):
            s.add(Chunk(tenant_id=tid, document_id=did, position=i, content=tx,
                        embedding=v, embedding_model="fake-1536"))
    await s.commit()
    return t1, u


def auth(u, t):
    return {"Authorization": f"Bearer {create_access_token(u.id, t.id)}"}


async def test_finds_own_chunk_first(app_client, db_session):
    _, c = app_client
    t1, u = await seed(db_session)
    r = await c.get("/search", params={"q": "one text 1"}, headers=auth(u, t1))
    assert r.status_code == 200
    body = r.json()
    assert body[0]["content"] == "one text 1"
    assert body[0]["score"] > 0.999


async def test_small_tenant_in_crowded_table(app_client, db_session):
    _, c = app_client
    t1, u = await seed(db_session, n1=3, n2=150)
    r = await c.get("/search", params={"q": "one text 0", "k": 10}, headers=auth(u, t1))
    got = sorted(h["content"] for h in r.json())
    assert got == ["one text 0", "one text 1", "one text 2"]


async def test_response_has_no_vector(app_client, db_session):
    _, c = app_client
    t1, u = await seed(db_session)
    r = await c.get("/search", params={"q": "x"}, headers=auth(u, t1))
    assert all(set(h) == {"document_id", "title", "position", "content", "score"} for h in r.json())


async def test_no_token_is_401(app_client):
    _, c = app_client
    assert (await c.get("/search", params={"q": "x"})).status_code == 401


async def test_k_over_limit_is_422(app_client, db_session):
    _, c = app_client
    t1, u = await seed(db_session)
    r = await c.get("/search", params={"q": "x", "k": 21}, headers=auth(u, t1))
    assert r.status_code == 422


async def test_embedding_failure_is_502(app_client, db_session):
    app, c = app_client
    app.state.embedder = FailingEmbedder()
    t1, u = await seed(db_session)
    assert (await c.get("/search", params={"q": "x"}, headers=auth(u, t1))).status_code == 502


async def test_61st_search_is_429(app_client, db_session):
    _, c = app_client
    t1, u = await seed(db_session)
    for _ in range(60):
        assert (await c.get("/search", params={"q": "x"}, headers=auth(u, t1))).status_code == 200
    assert (await c.get("/search", params={"q": "x"}, headers=auth(u, t1))).status_code == 429


async def test_k_limits_number_of_results(app_client, db_session):
    _, c = app_client
    t1, u = await seed(db_session, n1=5)
    r = await c.get("/search", params={"q": "x", "k": 2}, headers=auth(u, t1))
    assert len(r.json()) == 2


class FixedQuery:
    model_name = "fixed"

    async def embed(self, texts):
        v = [0.0] * 1536
        v[0] = 1.0
        return [v]


async def test_ranking_is_cosine_not_l2(app_client, db_session):
    app, c = app_client
    app.state.embedder = FixedQuery()
    t1, u = await seed(db_session, n1=0)
    d = Document(tenant_id=t1.id, title="x")
    db_session.add(d)
    await db_session.flush()
    a = [0.0] * 1536
    a[0] = 10.0
    b = [0.0] * 1536
    b[0], b[1] = 0.9, 0.5
    for i, (tx, v) in enumerate((("far-same-direction", a), ("near-other-direction", b))):
        db_session.add(Chunk(tenant_id=t1.id, document_id=d.id, position=i, content=tx,
                             embedding=v, embedding_model="m"))
    await db_session.commit()
    r = await c.get("/search", params={"q": "x"}, headers=auth(u, t1))
    assert [h["content"] for h in r.json()][0] == "far-same-direction"
