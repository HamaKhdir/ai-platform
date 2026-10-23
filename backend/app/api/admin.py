import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin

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
