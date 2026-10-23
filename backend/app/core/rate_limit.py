import hashlib

from redis.asyncio import Redis
from redis.exceptions import RedisError

PAIR_LIMIT = 5
IP_LIMIT = 20
WINDOW_SECONDS = 15 * 60


class RateLimited(Exception):
    def __init__(self, retry_after: int):
        super().__init__("rate limited")
        self.retry_after = retry_after


class LimiterUnavailable(Exception):
    """Redis is unreachable: callers must fail closed."""


def _digest(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()


class RateLimiter:
    def __init__(self, client: Redis, name: str, ip_limit: int,
                 pair_limit: int | None = None,
                 window: int = WINDOW_SECONDS):
        self._r = client
        self._name = name
        self._ip_limit = ip_limit
        self._pair_limit = pair_limit
        self._window = window

    def _pair_key(self, slug: str, email: str) -> str:
        return f"rl:{self._name}:{slug}:{_digest(email)}"

    def _ip_key(self, ip: str) -> str:
        return f"rl:{self._name}:ip:{ip}"

    async def _incr(self, key: str) -> int:
        async with self._r.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, self._window, nx=True)
            res = await pipe.execute()
        return int(res[0])

    async def reserve(self, slug: str, email: str, ip: str) -> None:
        """Atomically count this attempt BEFORE doing the expensive check."""
        try:
            ip_key = self._ip_key(ip)
            ip_n = await self._incr(ip_key)
            pair_n, pair_key = 0, None
            if self._pair_limit is not None:
                pair_key = self._pair_key(slug, email)
                pair_n = await self._incr(pair_key)
            over_pair = (
                pair_key is not None
                and self._pair_limit is not None
                and pair_n > self._pair_limit
            )
            if over_pair or ip_n > self._ip_limit:
                hit = pair_key if (over_pair and pair_key is not None) else ip_key
                ttl = await self._r.ttl(hit)
                raise RateLimited(max(int(ttl), 1))
        except RedisError as exc:
            raise LimiterUnavailable from exc

    async def release_success(self, slug: str, email: str, ip: str) -> None:
        try:
            if self._pair_limit is not None:
                await self._r.delete(self._pair_key(slug, email))
            ip_key = self._ip_key(ip)
            if int(await self._r.get(ip_key) or 0) > 0:
                await self._r.decr(ip_key)
        except RedisError as exc:
            raise LimiterUnavailable from exc


def LoginLimiter(client: Redis) -> RateLimiter:
    return RateLimiter(client, "login", IP_LIMIT, PAIR_LIMIT)
