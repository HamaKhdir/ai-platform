from types import SimpleNamespace

import pytest_asyncio
from fastapi import FastAPI, Response
from httpx import ASGITransport, AsyncClient

from app.core import cookies
from app.core.cookies import clear_auth_cookies, csrf_ok, set_auth_cookies


@pytest_asyncio.fixture
async def client():
    app = FastAPI()

    @app.get("/set")
    async def _set(response: Response):
        set_auth_cookies(response, "ACCESS", "REFRESH")
        return {}

    @app.get("/clear")
    async def _clear(response: Response):
        clear_auth_cookies(response)
        return {}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c


def _by_name(r):
    out = {}
    for h in r.headers.get_list("set-cookie"):
        out[h.split("=", 1)[0]] = h.lower()
    return out


async def test_three_cookies_with_expected_flags(client):
    c = _by_name(await client.get("/set"))
    assert set(c) == {"access_token", "refresh_token", "csrf_token"}
    for name in ("access_token", "refresh_token"):
        assert "httponly" in c[name]
    assert "httponly" not in c["csrf_token"]
    for v in c.values():
        assert "samesite=strict" in v
        assert "secure" not in v


async def test_paths_and_lifetimes(client):
    c = _by_name(await client.get("/set"))
    assert "path=/;" in c["access_token"] + ";" and "max-age=900" in c["access_token"]
    assert "path=/auth" in c["refresh_token"] and "max-age=2592000" in c["refresh_token"]
    assert "path=/;" in c["csrf_token"] + ";"


async def test_csrf_value_is_random_per_login(client):
    a = _by_name(await client.get("/set"))["csrf_token"]
    b = _by_name(await client.get("/set"))["csrf_token"]
    assert a != b


async def test_secure_flag_in_prod(client, monkeypatch):
    real = cookies.get_settings()
    monkeypatch.setattr(cookies, "get_settings", lambda: SimpleNamespace(
        app_env="prod", cookie_auth_path="/api/auth",
        access_cookie_max_age=real.access_cookie_max_age,
        refresh_cookie_max_age=real.refresh_cookie_max_age))
    c = _by_name(await client.get("/set"))
    assert all("secure" in v for v in c.values())
    assert "path=/api/auth" in c["refresh_token"]


async def test_clear_uses_same_paths(client):
    c = _by_name(await client.get("/clear"))
    assert "path=/auth" in c["refresh_token"]
    assert all("max-age=0" in v for v in c.values())


def test_csrf_ok():
    assert csrf_ok("abc", "abc") is True
    assert csrf_ok("abc", "abd") is False
    assert csrf_ok(None, "abc") is False
    assert csrf_ok("abc", None) is False
    assert csrf_ok("", "") is False
