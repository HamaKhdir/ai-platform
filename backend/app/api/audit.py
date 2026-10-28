import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.models import AuditLog, User

router = APIRouter(tags=["audit"])

AUDIT_LIMIT = 200


class AuditItem(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    user_email: str | None
    action: str
    target_id: uuid.UUID | None
    target_title: str | None
    created_at: datetime


@router.get("/audit", response_model=list[AuditItem])
async def list_audit(session: AsyncSession = Depends(require_admin)) -> list[AuditItem]:
    rows = (await session.execute(
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.user_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(AUDIT_LIMIT)
    )).all()
    return [AuditItem(
        id=r.id, user_id=r.user_id, user_email=email, action=r.action, target_id=r.target_id,
        target_title=r.target_title, created_at=r.created_at,
    ) for r, email in rows]
