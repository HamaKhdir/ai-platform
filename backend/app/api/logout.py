from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_refresh_limiter, get_session_factory
from app.api.token_refresh import RefreshRequest
from app.core.denylist import DenylistUnavailable, deny
from app.core.rate_limit import LimiterUnavailable, RateLimited
from app.core.refresh import find_owner, revoke_family
from app.core.security import TokenError, decode_claims

router = APIRouter(prefix="/auth", tags=["auth"])
_bearer = HTTPBearer(auto_error=False)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    body: RefreshRequest,
    request: Request,
    factory: async_sessionmaker[AsyncSession] = Depends(get_session_factory),
    limiter=Depends(get_refresh_limiter),
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> Response:
    ip = request.client.host if request.client else "unknown"
    try:
        await limiter.reserve("", "", ip)
    except RateLimited as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "too many attempts",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
    except LimiterUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable") from None
    if credentials is not None:
        try:
            claims = decode_claims(credentials.credentials)
        except TokenError:
            claims = None
        if claims is not None:
            try:
                await deny(request.app.state.redis, claims.jti, claims.exp)
            except DenylistUnavailable:
                raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable") from None
    async with factory() as session:
        async with session.begin():
            owner = await find_owner(session, body.refresh_token)
            if owner is not None:
                tenant_id, _user, family_id = owner
                q = text("SELECT set_config('app.current_tenant', :t, true)")
                await session.execute(q, {"t": str(tenant_id)})
                await revoke_family(session, family_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
