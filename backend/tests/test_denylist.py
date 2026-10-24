import time

import pytest
from redis.asyncio import Redis

from app.core.denylist import PREFIX, DenylistUnavailable, deny, is_denied


async def test_denied_jti_is_found(redis_client):
    await deny(redis_client, "abc", int(time.time()) + 600)
    assert await is_denied(redis_client, "abc") is True


async def test_unknown_jti_is_not_denied(redis_client):
    assert await is_denied(redis_client, "never-seen") is False


async def test_ttl_matches_remaining_lifetime(redis_client):
    await deny(redis_client, "ttl", int(time.time()) + 600)
    ttl = await redis_client.ttl(PREFIX + "ttl")
    assert 590 <= ttl <= 600


async def test_expired_token_is_not_written(redis_client):
    await deny(redis_client, "old", int(time.time()) - 5)
    assert await redis_client.exists(PREFIX + "old") == 0


async def test_redis_down_raises_unavailable():
    dead = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.3, retry=None)
    with pytest.raises(DenylistUnavailable):
        await deny(dead, "x", int(time.time()) + 600)
    with pytest.raises(DenylistUnavailable):
        await is_denied(dead, "x")
    await dead.aclose()
