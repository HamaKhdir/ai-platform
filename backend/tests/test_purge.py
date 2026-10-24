import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.purge import LOCK_KEY, purge_loop, run_purge_once
from app.models import RefreshToken, Tenant, User


async def seed_tokens(s, ages_days):
    t = Tenant(name="One", slug="one")
    s.add(t)
    await s.flush()
    u = User(tenant_id=t.id, email="a@x.com", password_hash="h")
    s.add(u)
    await s.flush()
    now = datetime.now(UTC)
    for i, age in enumerate(ages_days):
        s.add(RefreshToken(
            tenant_id=t.id, user_id=u.id, token_hash=f"{i:064d}",
            family_id=uuid.uuid4(), expires_at=now - timedelta(days=age),
        ))
    await s.commit()


async def remaining(s):
    return (await s.execute(text("SELECT count(*) FROM refresh_tokens"))).scalar_one()


def factory(db_engine):
    return async_sessionmaker(db_engine, expire_on_commit=False)


async def test_second_call_while_locked_returns_none(redis_client, db_engine):
    f = factory(db_engine)
    assert await run_purge_once(redis_client, f, 60) is not None
    assert await run_purge_once(redis_client, f, 60) is None


async def test_lock_ttl_is_below_interval(redis_client, db_engine):
    await run_purge_once(redis_client, factory(db_engine), 60)
    ttl = await redis_client.ttl(LOCK_KEY)
    assert 0 < ttl <= 55


async def test_deletes_only_old_expired_tokens(db_session, redis_client, db_engine):
    await seed_tokens(db_session, [30, 30, 1])
    n = await run_purge_once(redis_client, factory(db_engine), 60)
    assert n == 2
    assert await remaining(db_session) == 1


async def test_loop_survives_errors(db_engine):
    from redis.asyncio import Redis

    dead = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2, retry=None)
    task = asyncio.create_task(purge_loop(dead, factory(db_engine), 0.05))
    await asyncio.sleep(0.4)
    assert not task.done()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await dead.aclose()


async def test_loop_can_be_cancelled(redis_client, db_engine):
    task = asyncio.create_task(purge_loop(redis_client, factory(db_engine), 3600))
    await asyncio.sleep(0.2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
