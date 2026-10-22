import uuid
from collections.abc import AsyncIterator

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.security import TokenError, decode_access_token
from app.db.session import SessionLocal

_bearer = HTTPBearer(auto_error=False)


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return SessionLocal


async def get_tenant_session(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    factory: async_sessionmaker[AsyncSession] = Depends(get_session_factory),
) -> AsyncIterator[AsyncSession]:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
    try:
        _user_id, tenant_id = decode_access_token(credentials.credentials)
    except TokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")

    async with factory() as session:
        async with session.begin():
            await session.execute(
                text("SELECT set_config('app.current_tenant', :t, true)"),
                {"t": str(tenant_id)},
            )
            yield session


def get_current_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> uuid.UUID:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
    try:
        user_id, _tenant_id = decode_access_token(credentials.credentials)
    except TokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
    return user_id


_redis_client = None


def get_redis():
    global _redis_client
    if _redis_client is None:
        from redis.asyncio import Redis

        from app.core.config import get_settings

        st = get_settings()
        _redis_client = Redis(
            host=st.redis_host,
            port=st.redis_port,
            password=st.redis_password.get_secret_value(),
            db=st.redis_db,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
    return _redis_client


def get_limiter():
    from app.core.rate_limit import LoginLimiter

    return LoginLimiter(get_redis())
