import asyncio
import logging

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = logging.getLogger(__name__)
LOCK_KEY = "purge:lock"


async def run_purge_once(
    client: Redis, factory: async_sessionmaker[AsyncSession], interval: int
) -> int | None:
    """Delete expired refresh tokens. Returns the count, or None if another replica holds the lock."""
    ttl = max(interval - 5, 1)
    if not await client.set(LOCK_KEY, "1", nx=True, ex=ttl):
        return None
    async with factory() as session:
        async with session.begin():
            result = await session.execute(text("SELECT purge_expired_refresh_tokens()"))
            return int(result.scalar_one())


async def purge_loop(
    client: Redis, factory: async_sessionmaker[AsyncSession], interval: int
) -> None:
    while True:
        try:
            deleted = await run_purge_once(client, factory, interval)
            if deleted is not None:
                logger.info("purged %s expired refresh tokens", deleted)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("purge run failed; will retry next interval")
        await asyncio.sleep(interval)
