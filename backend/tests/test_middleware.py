import logging
import re

import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.logging import request_id_var
from app.core.middleware import RequestIdMiddleware

UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


@pytest_asyncio.fixture
async def client():
    app = FastAPI()
    app.add_middleware(RequestIdMiddleware)

    @app.get("/ping")
    async def ping():
        return {"rid": request_id_var.get()}

    @app.get("/boom")
    async def boom():
        raise RuntimeError("x")

    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False),
                           base_url="http://t") as c:
        yield c


async def test_valid_incoming_id_is_kept_and_echoed(client):
    r = await client.get("/ping", headers={"X-Request-ID": "abc-12345678"})
    assert r.headers["X-Request-ID"] == "abc-12345678"
    assert r.json()["rid"] == "abc-12345678"


async def test_missing_id_gets_a_uuid(client):
    r = await client.get("/ping")
    assert UUID.match(r.headers["X-Request-ID"])


async def test_bad_ids_are_replaced(client):
    for bad in ("short", "x" * 65, "has space 12345", "semi;colon-123456", "a/b/c/d/e/f/g"):
        r = await client.get("/ping", headers={"X-Request-ID": bad})
        assert r.headers["X-Request-ID"] != bad
        assert UUID.match(r.headers["X-Request-ID"])


async def test_access_log_has_no_query_string_or_auth(client, caplog):
    caplog.set_level(logging.INFO, logger="app.access")
    await client.get("/ping?q=secret-search&token=abc",
                     headers={"Authorization": "Bearer top-secret-token"})
    text = " ".join(r.getMessage() for r in caplog.records if r.name == "app.access")
    assert "GET /ping -> 200" in text
    assert "secret-search" not in text and "top-secret-token" not in text


async def test_error_is_logged_as_500_and_context_is_reset(client, caplog):
    caplog.set_level(logging.INFO, logger="app.access")
    await client.get("/boom")
    assert any("GET /boom -> 500" in r.getMessage() for r in caplog.records)
    assert request_id_var.get() == "-"
