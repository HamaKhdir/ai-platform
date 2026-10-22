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


def _pair_key(slug: str, email: str) -> str:
    digest = hashlib.sha256(email.strip().lower().encode()).hexdigest()
    return f"rl:login:{slug}:{digest}"


def _ip_key(ip: str) -> str:
    return f"rl:login:ip:{ip}"


class LoginLimiter:
    def __init__(self, client: Redis):
        self._r = client

    async def check(self, slug: str, email: str, ip: str) -> None:
        try:
            pair_key, ip_key = _pair_key(slug, email), _ip_key(ip)
            pair = int(await self._r.get(pair_key) or 0)
            ipc = int(await self._r.get(ip_key) or 0)
            if pair >= PAIR_LIMIT or ipc >= IP_LIMIT:
                key = pair_key if pair >= PAIR_LIMIT else ip_key
                ttl = await self._r.ttl(key)
                raise RateLimited(max(int(ttl), 1))
        except RedisError as exc:
            raise LimiterUnavailable from exc

    async def record_failure(self, slug: str, email: str, ip: str) -> None:
        try:
            for key in (_pair_key(slug, email), _ip_key(ip)):
                async with self._r.pipeline(transaction=True) as pipe:
                    pipe.incr(key)
                    pipe.expire(key, WINDOW_SECONDS, nx=True)
                    await pipe.execute()
        except RedisError as exc:
            raise LimiterUnavailable from exc

    async def reset(self, slug: str, email: str) -> None:
        try:
            await self._r.delete(_pair_key(slug, email))
        except RedisError as exc:
            raise LimiterUnavailable from exc

    async def reserve(self, slug: str, email: str, ip: str) -> None:
        """Atomically count this attempt BEFORE checking the password."""
        try:
            pair_key, ip_key = _pair_key(slug, email), _ip_key(ip)
            counts = []
            for key in (pair_key, ip_key):
                async with self._r.pipeline(transaction=True) as pipe:
                    pipe.incr(key)
                    pipe.expire(key, WINDOW_SECONDS, nx=True)
                    res = await pipe.execute()
                counts.append(int(res[0]))
            if counts[0] > PAIR_LIMIT or counts[1] > IP_LIMIT:
                key = pair_key if counts[0] > PAIR_LIMIT else ip_key
                ttl = await self._r.ttl(key)
                raise RateLimited(max(int(ttl), 1))
        except RedisError as exc:
            raise LimiterUnavailable from exc

    async def release_success(self, slug: str, email: str, ip: str) -> None:
        """Successful login: clear the pair counter and give the IP slot back."""
        try:
            await self._r.delete(_pair_key(slug, email))
            ip_key = _ip_key(ip)
            if int(await self._r.get(ip_key) or 0) > 0:
                await self._r.decr(ip_key)
        except RedisError as exc:
            raise LimiterUnavailable from exc
