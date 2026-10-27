import uuid
from datetime import UTC, date, datetime

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Usage


def current_month() -> date:
    return datetime.now(UTC).date().replace(day=1)


async def reserve_question(session: AsyncSession, tenant_id: uuid.UUID, limit: int) -> bool:
    """Atomically take one question from this month's budget; False when it is used up."""
    base = insert(Usage).values(tenant_id=tenant_id, month=current_month(), questions=1)
    stmt = base.on_conflict_do_update(
        index_elements=[Usage.tenant_id, Usage.month],
        set_={"questions": Usage.questions + 1},
        where=Usage.questions < limit,
    ).returning(Usage.questions)
    return (await session.execute(stmt)).first() is not None


async def release_question(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    await session.execute(
        update(Usage)
        .where(Usage.tenant_id == tenant_id, Usage.month == current_month(), Usage.questions > 0)
        .values(questions=Usage.questions - 1)
    )


async def add_tokens(session: AsyncSession, tenant_id: uuid.UUID, prompt: int, completion: int) -> None:
    await session.execute(
        update(Usage)
        .where(Usage.tenant_id == tenant_id, Usage.month == current_month())
        .values(
            llm_prompt_tokens=Usage.llm_prompt_tokens + prompt,
            llm_completion_tokens=Usage.llm_completion_tokens + completion,
        )
    )
