from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_limiter, get_session_factory
from app.core.config import get_settings
from app.core.cookies import set_auth_cookies
from app.core.rate_limit import LimiterUnavailable, RateLimited
from app.core.refresh import issue
from app.core.security import (
    create_access_token,
    hash_password,
    needs_rehash,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])

# dummy hash so timing is similar when the user does not exist
_DUMMY_HASH = hash_password("not-a-real-password-for-timing")


class LoginRequest(BaseModel):
    slug: str
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str | None = None
    token_type: str = "bearer"


class LoginResponse(TokenResponse):
    refresh_token: str | None = None


def _invalid() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid credentials")


async def _find_user(session: AsyncSession, slug: str, email: str):
    tenant_id = (
        await session.execute(
            text("SELECT id FROM tenants WHERE slug = :s"), {"s": slug}
        )
    ).scalar_one_or_none()
    if tenant_id is None:
        return None, None
    await session.execute(
        text("SELECT set_config('app.current_tenant', :t, true)"),
        {"t": str(tenant_id)},
    )
    row = (
        await session.execute(
            text("SELECT id, password_hash, is_active FROM users WHERE email = :e"),
            {"e": email},
        )
    ).one_or_none()
    return tenant_id, row


@router.post("/login", response_model=LoginResponse, response_model_exclude_none=True)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    factory: async_sessionmaker[AsyncSession] = Depends(get_session_factory),
    limiter=Depends(get_limiter),
) -> LoginResponse:
    email = body.email.strip().lower()
    ip = request.client.host if request.client else "unknown"
    try:
        await limiter.reserve(body.slug, email, ip)
    except RateLimited as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "too many attempts",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
    except LimiterUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable") from None

    token = None
    refresh_raw = None
    async with factory() as session:
        async with session.begin():
            tenant_id, row = await _find_user(session, body.slug, email)

            stored = row.password_hash if row is not None else _DUMMY_HASH
            ok = verify_password(stored, body.password)
            if row is not None and ok and row.is_active:
                if needs_rehash(row.password_hash):
                    await session.execute(
                        text("UPDATE users SET password_hash = :h WHERE id = :i"),
                        {"h": hash_password(body.password), "i": row.id},
                    )
                token = create_access_token(row.id, tenant_id)
                refresh_raw = await issue(session, row.id, tenant_id)

    try:
        if token is not None:
            await limiter.release_success(body.slug, email, ip)
    except LimiterUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable") from None
    if token is None or refresh_raw is None:
        raise _invalid()
    set_auth_cookies(response, token, refresh_raw)
    if not get_settings().login_returns_tokens:
        return LoginResponse()
    return LoginResponse(access_token=token, refresh_token=refresh_raw)
