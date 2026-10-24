import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_admin_patch_limiter,
    get_admin_users_limiter,
    get_current_tenant_id,
    require_admin,
)
from app.core.denylist import DenylistUnavailable, allow_user, deny_user
from app.core.rate_limit import LimiterUnavailable, RateLimited
from app.services.users import UserError, create_user, update_user

router = APIRouter(prefix="/admin", tags=["admin"])


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    is_active: bool


@router.get("/users", response_model=list[UserOut])
async def list_users(
    session: AsyncSession = Depends(require_admin),
) -> list[UserOut]:
    q = text("SELECT id, email, role, is_active FROM users ORDER BY email")
    rows = (await session.execute(q)).all()
    return [
        UserOut(id=r.id, email=r.email, role=r.role, is_active=r.is_active)
        for r in rows
    ]


class UserIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)
    role: str = "member"


class UserPatch(BaseModel):
    role: str | None = None
    is_active: bool | None = None


_CODES = {"exists": 409, "last_admin": 409, "not_found": 404}


def _http(exc: UserError) -> HTTPException:
    return HTTPException(_CODES.get(exc.code, 422), exc.code)


def _out(u) -> UserOut:
    return UserOut(id=u.id, email=u.email, role=u.role, is_active=u.is_active)


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def add_user(
    body: UserIn,
    request: Request,
    session: AsyncSession = Depends(require_admin),
    tenant_id: uuid.UUID = Depends(get_current_tenant_id),
    limiter=Depends(get_admin_users_limiter),
) -> UserOut:
    ip = request.client.host if request.client else "unknown"
    try:
        await limiter.reserve(str(tenant_id), "", ip)
    except RateLimited as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "too many requests",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
    except LimiterUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable") from None
    try:
        return _out(await create_user(session, tenant_id, body.email, body.password, body.role))
    except UserError as exc:
        raise _http(exc) from None


@router.patch("/users/{user_id}", response_model=UserOut)
async def patch_user(
    user_id: uuid.UUID,
    body: UserPatch,
    request: Request,
    session: AsyncSession = Depends(require_admin),
    tenant_id: uuid.UUID = Depends(get_current_tenant_id),
    limiter=Depends(get_admin_patch_limiter),
) -> UserOut:
    ip = request.client.host if request.client else "unknown"
    try:
        await limiter.reserve(str(tenant_id), "", ip)
    except RateLimited as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "too many requests",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
    except LimiterUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable") from None
    try:
        user = await update_user(session, user_id, body.role, body.is_active)
    except UserError as exc:
        raise _http(exc) from None
    try:
        if body.is_active is False:
            await deny_user(request.app.state.redis, user.id)
        elif body.is_active is True:
            await allow_user(request.app.state.redis, user.id)
    except DenylistUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable") from None
    return _out(user)
