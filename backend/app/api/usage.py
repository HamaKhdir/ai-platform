from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.config import get_settings
from app.models import Usage
from app.services.usage import current_month

router = APIRouter(tags=["usage"])


class UsageOut(BaseModel):
    month: date
    questions: int
    limit: int
    prompt_tokens: int
    completion_tokens: int


@router.get("/usage", response_model=UsageOut)
async def get_usage(session: AsyncSession = Depends(require_admin)) -> UsageOut:
    month = current_month()
    row = (await session.execute(select(Usage).where(Usage.month == month))).scalar_one_or_none()
    return UsageOut(
        month=month,
        questions=row.questions if row else 0,
        limit=get_settings().monthly_question_limit,
        prompt_tokens=row.llm_prompt_tokens if row else 0,
        completion_tokens=row.llm_completion_tokens if row else 0,
    )
