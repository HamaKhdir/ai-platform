import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user_id, get_tenant_session

router = APIRouter(tags=["me"])


class MeResponse(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    is_active: bool


@router.get("/me", response_model=MeResponse)
async def me(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_tenant_session),
) -> MeResponse:
    row = (
        await session.execute(
            text("SELECT id, email, role, is_active FROM users WHERE id = :i"),
            {"i": user_id},
        )
    ).one_or_none()
    if row is None or not row.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
    return MeResponse(id=row.id, email=row.email, role=row.role, is_active=row.is_active)
