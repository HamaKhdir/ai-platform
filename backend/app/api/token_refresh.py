from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.auth import TokenResponse
from app.api.deps import get_refresh_limiter, get_session_factory
from app.core.rate_limit import LimiterUnavailable, RateLimited
from app.core.refresh import REUSED, find_owner, rotate
from app.core.security import create_access_token

router = APIRouter(prefix="/auth", tags=["auth"])


class RefreshRequest(BaseModel):
    refresh_token: str


class RefreshResponse(TokenResponse):
    refresh_token: str


def _invalid() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid refresh token")


@router.post("/refresh", response_model=RefreshResponse)
async def refresh(
    body: RefreshRequest,
    request: Request,
    factory: async_sessionmaker[AsyncSession] = Depends(get_session_factory),
    limiter=Depends(get_refresh_limiter),
) -> RefreshResponse:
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
    outcome = None
    owner = None
    async with factory() as session:
        async with session.begin():
            owner = await find_owner(session, body.refresh_token)
            if owner is not None:
                tenant_id, user_id, _family = owner
                q = text("SELECT set_config('app.current_tenant', :t, true)")
                await session.execute(q, {"t": str(tenant_id)})
                outcome = await rotate(session, body.refresh_token)
    if owner is None or outcome is None or outcome is REUSED:
        raise _invalid()
    access = create_access_token(user_id, tenant_id)
    return RefreshResponse(access_token=access, refresh_token=outcome)
