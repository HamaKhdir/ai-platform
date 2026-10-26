import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import Session

from app.api.ask import router
from app.api.deps import get_ask_limiter, get_session_factory
from app.core.embedding import FakeEmbedder
from app.core.llm import LLMError
from app.core.rate_limit import RateLimiter
from app.services.ask import NOT_FOUND
from tests.test_search import auth, seed


class SpyLLM:
    model_name = "spy"

    def __init__(self, answer="The answer [1]."):
        self.answer = answer
        self.calls = []

    async def complete(self, system, user):
        self.calls.append((system, user))
        return self.answer


class FailingLLM:
    model_name = "failing"

    async def complete(self, system, user):
        raise LLMError("down")


@pytest_asyncio.fixture
async def ask_client(db_engine, redis_client):
    maker = async_sessionmaker(db_engine, expire_on_commit=False, info={"as_runtime": True})

    @event.listens_for(Session, "after_begin")
    def _as_runtime(session, transaction, connection):
        if session.info.get("as_runtime"):
            connection.exec_driver_sql("SET LOCAL ROLE app_runtime")

    app = FastAPI()
    app.state.redis = redis_client
    app.state.embedder = FakeEmbedder()
    app.state.llm = SpyLLM()
    app.include_router(router)
    app.dependency_overrides[get_session_factory] = lambda: maker
    app.dependency_overrides[get_ask_limiter] = (
        lambda: RateLimiter(redis_client, "ask", ip_limit=1000, pair_limit=10)
    )
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            yield app, c
    finally:
        event.remove(Session, "after_begin", _as_runtime)


async def test_answers_with_sources_and_no_chunk_text(ask_client, db_session):
    app, c = ask_client
    t1, u = await seed(db_session)
    r = await c.post("/ask", json={"q": "one text 1"}, headers=auth(u, t1))
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == "The answer [1]."
    assert body["sources"] and set(body["sources"][0]) == {"document_id", "title", "position", "score"}
    assert len(app.state.llm.calls) == 1
    assert "one text 1" in app.state.llm.calls[0][1]


async def test_not_found_does_not_call_the_llm(ask_client, db_session):
    app, c = ask_client
    t1, u = await seed(db_session, n1=0)
    r = await c.post("/ask", json={"q": "anything"}, headers=auth(u, t1))
    assert r.json() == {"answer": NOT_FOUND, "sources": []}
    assert app.state.llm.calls == []


async def test_llm_failure_is_502(ask_client, db_session):
    app, c = ask_client
    app.state.llm = FailingLLM()
    t1, u = await seed(db_session)
    r = await c.post("/ask", json={"q": "one text 1"}, headers=auth(u, t1))
    assert r.status_code == 502


async def test_k_above_setting_is_422_and_no_token_is_401(ask_client, db_session):
    _, c = ask_client
    t1, u = await seed(db_session)
    r = await c.post("/ask", json={"q": "x", "k": 9}, headers=auth(u, t1))
    assert r.status_code == 422
    assert (await c.post("/ask", json={"q": "x"})).status_code == 401


async def test_low_score_chunks_are_not_sent_or_returned(ask_client, db_session, monkeypatch):
    from app.api import ask as ask_module

    class Strict:
        ask_min_score = 0.999
        ask_max_k = 8

    monkeypatch.setattr(ask_module, "get_settings", lambda: Strict())
    app, c = ask_client
    t1, u = await seed(db_session, n1=3)
    r = await c.post("/ask", json={"q": "one text 1", "k": 5}, headers=auth(u, t1))
    body = r.json()
    assert r.status_code == 200
    assert len(body["sources"]) == 1
    assert body["sources"][0]["score"] >= 0.999
    sent = app.state.llm.calls[0][1]
    assert sent.count("<document id=") == 1
    assert "one text 1" in sent and "one text 0" not in sent and "one text 2" not in sent
