import uuid
from collections.abc import AsyncIterator

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.cookies import ACCESS, CSRF, csrf_ok
from app.core.denylist import DenylistUnavailable, is_denied, is_user_denied
from app.core.security import Claims, TokenError, decode_claims
from app.db.session import SessionLocal

_bearer = HTTPBearer(auto_error=False)
_UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return SessionLocal


async def get_claims(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> Claims:
    if credentials is not None:
        raw: str | None = credentials.credentials
        from_cookie = False
    else:
        raw = request.cookies.get(ACCESS)
        from_cookie = True
    if not raw:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
    if from_cookie and request.method in _UNSAFE and not csrf_ok(
        request.cookies.get(CSRF), request.headers.get("X-CSRF-Token")
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "csrf check failed")
    try:
        claims = decode_claims(raw)
    except TokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated") from None
    try:
        redis = request.app.state.redis
        denied = await is_denied(redis, claims.jti) or await is_user_denied(redis, claims.user_id)
    except DenylistUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable") from None
    if denied:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
    return claims


async def get_tenant_session(
    claims: Claims = Depends(get_claims),
    factory: async_sessionmaker[AsyncSession] = Depends(get_session_factory),
) -> AsyncIterator[AsyncSession]:
    tenant_id = claims.tenant_id
    async with factory() as session:
        async with session.begin():
            await session.execute(
                text("SELECT set_config('app.current_tenant', :t, true)"),
                {"t": str(tenant_id)},
            )
            yield session


def get_current_user_id(claims: Claims = Depends(get_claims)) -> uuid.UUID:
    return claims.user_id


def get_current_tenant_id(claims: Claims = Depends(get_claims)) -> uuid.UUID:
    return claims.tenant_id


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


def get_ask_limiter(request: Request):
    from app.core.rate_limit import RateLimiter

    return RateLimiter(request.app.state.redis, "ask", ip_limit=1000, pair_limit=10)


def get_admin_users_limiter(request: Request):
    from app.core.rate_limit import RateLimiter

    return RateLimiter(request.app.state.redis, "admin_users", ip_limit=1000, pair_limit=20)


def get_admin_patch_limiter(request: Request):
    from app.core.rate_limit import RateLimiter

    return RateLimiter(request.app.state.redis, "admin_patch", ip_limit=1000, pair_limit=120)
