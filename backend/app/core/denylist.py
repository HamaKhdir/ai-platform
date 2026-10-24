import time

from redis.asyncio import Redis
from redis.exceptions import RedisError

PREFIX = "deny:jti:"
USER_PREFIX = "deny:user:"
USER_TTL = 900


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


async def deny_user(client: Redis, user_id: object, ttl: int = USER_TTL) -> None:
    try:
        await client.set(USER_PREFIX + str(user_id), "1", ex=ttl)
    except (RedisError, OSError):
        raise DenylistUnavailable from None


async def allow_user(client: Redis, user_id: object) -> None:
    try:
        await client.delete(USER_PREFIX + str(user_id))
    except (RedisError, OSError):
        raise DenylistUnavailable from None


async def is_user_denied(client: Redis, user_id: object) -> bool:
    try:
        return bool(await client.exists(USER_PREFIX + str(user_id)))
    except (RedisError, OSError):
        raise DenylistUnavailable from None
