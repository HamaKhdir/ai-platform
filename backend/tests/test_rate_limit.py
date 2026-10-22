import pytest

from app.core.rate_limit import (
    IP_LIMIT,
    PAIR_LIMIT,
    LimiterUnavailable,
    LoginLimiter,
    RateLimited,
)


async def _fail(lim, n, slug="one", email="a@x.com", ip="1.1.1.1"):
    for _ in range(n):
        await lim.record_failure(slug, email, ip)


async def test_under_limit_is_allowed(redis_client):
    lim = LoginLimiter(redis_client)
    await _fail(lim, PAIR_LIMIT - 1)
    await lim.check("one", "a@x.com", "1.1.1.1")


async def test_pair_limit_blocks_with_retry_after(redis_client):
    lim = LoginLimiter(redis_client)
    await _fail(lim, PAIR_LIMIT)
    with pytest.raises(RateLimited) as e:
        await lim.check("one", "a@x.com", "9.9.9.9")
    assert 0 < e.value.retry_after <= 900


async def test_email_case_does_not_bypass_limit(redis_client):
    lim = LoginLimiter(redis_client)
    await _fail(lim, PAIR_LIMIT)
    with pytest.raises(RateLimited):
        await lim.check("one", " A@X.com ", "9.9.9.9")


async def test_other_account_is_not_blocked(redis_client):
    lim = LoginLimiter(redis_client)
    await _fail(lim, PAIR_LIMIT)
    await lim.check("one", "b@x.com", "9.9.9.9")
    await lim.check("two", "a@x.com", "9.9.9.9")


async def test_ip_limit_blocks_across_accounts(redis_client):
    lim = LoginLimiter(redis_client)
    for i in range(IP_LIMIT):
        await lim.record_failure("one", f"u{i}@x.com", "2.2.2.2")
    with pytest.raises(RateLimited):
        await lim.check("one", "fresh@x.com", "2.2.2.2")


async def test_reset_clears_pair_counter(redis_client):
    lim = LoginLimiter(redis_client)
    await _fail(lim, PAIR_LIMIT)
    await lim.reset("one", "a@x.com")
    await lim.check("one", "a@x.com", "9.9.9.9")


async def test_window_expiry_is_set_once(redis_client):
    lim = LoginLimiter(redis_client)
    await _fail(lim, 3)
    keys = [k async for k in redis_client.scan_iter("rl:login:one:*")]
    assert len(keys) == 1
    assert 0 < await redis_client.ttl(keys[0]) <= 900


async def test_email_is_not_stored_in_redis_keys(redis_client):
    lim = LoginLimiter(redis_client)
    await _fail(lim, 1)
    keys = [k.decode() async for k in redis_client.scan_iter("rl:*")]
    assert keys and all("a@x.com" not in k for k in keys)


async def test_unreachable_redis_fails_closed():
    from redis.asyncio import Redis

    dead = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.5)
    lim = LoginLimiter(dead)
    with pytest.raises(LimiterUnavailable):
        await lim.check("one", "a@x.com", "1.1.1.1")
    await dead.aclose()


async def test_later_failures_do_not_extend_the_window(redis_client):
    lim = LoginLimiter(redis_client)
    await _fail(lim, 1)
    key = [k async for k in redis_client.scan_iter("rl:login:one:*")][0]
    await redis_client.expire(key, 300)
    await _fail(lim, 1)
    assert 0 < await redis_client.ttl(key) <= 300


async def test_successes_do_not_fill_ip_limit(redis_client):
    lim = LoginLimiter(redis_client)
    for i in range(IP_LIMIT + 10):
        email = f"u{i}@x.com"
        await lim.reserve("one", email, "3.3.3.3")
        await lim.release_success("one", email, "3.3.3.3")


async def test_failures_still_fill_ip_limit_via_reserve(redis_client):
    lim = LoginLimiter(redis_client)
    with pytest.raises(RateLimited):
        for i in range(IP_LIMIT + 1):
            await lim.reserve("one", f"u{i}@x.com", "4.4.4.4")


async def test_release_never_goes_below_zero(redis_client):
    lim = LoginLimiter(redis_client)
    await lim.release_success("one", "a@x.com", "5.5.5.5")
    await lim.release_success("one", "a@x.com", "5.5.5.5")
    assert int(await redis_client.get("rl:login:ip:5.5.5.5") or 0) >= 0
