import uuid
from collections.abc import AsyncIterator

from fastapi import Depends, HTTPException, Request, status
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
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated") from None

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
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated") from None
    return user_id


def get_current_tenant_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> uuid.UUID:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
    try:
        _user_id, tenant_id = decode_access_token(credentials.credentials)
    except TokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated") from None
    return tenant_id


def get_limiter(request: Request):
    from app.core.rate_limit import LoginLimiter

    return LoginLimiter(request.app.state.redis)


def get_refresh_limiter(request: Request):
    from app.core.rate_limit import RateLimiter

    return RateLimiter(request.app.state.redis, "refresh", ip_limit=60)


async def require_admin(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_tenant_session),
) -> AsyncSession:
    q = text("SELECT role, is_active FROM users WHERE id = :i")
    row = (await session.execute(q, {"i": user_id})).first()
    if row is None or not row.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
    if row.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "forbidden")
    return session


def get_documents_limiter(request: Request):
    from app.core.rate_limit import RateLimiter

    return RateLimiter(request.app.state.redis, "documents", ip_limit=1000, pair_limit=10)


def get_search_limiter(request: Request):
    from app.core.rate_limit import RateLimiter

    return RateLimiter(request.app.state.redis, "search", ip_limit=1000, pair_limit=60)
