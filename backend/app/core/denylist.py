import time

from redis.asyncio import Redis
from redis.exceptions import RedisError

PREFIX = "deny:jti:"


class DenylistUnavailable(Exception):
    """Redis could not be reached: callers must fail closed."""


async def deny(client: Redis, jti: str, exp: int) -> None:
    ttl = exp - int(time.time())
    if ttl <= 0:
        return
    try:
        await client.set(PREFIX + jti, "1", ex=ttl)
    except (RedisError, OSError):
        raise DenylistUnavailable from None


async def is_denied(client: Redis, jti: str) -> bool:
    try:
        return bool(await client.exists(PREFIX + jti))
    except (RedisError, OSError):
        raise DenylistUnavailable from None
