import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_ask_limiter, get_current_tenant_id, get_tenant_session
from app.api.search import SEARCH_SQL, Hit
from app.core.config import get_settings
from app.core.embedding import EmbeddingError
from app.core.llm import LLMError
from app.core.rate_limit import LimiterUnavailable, RateLimited
from app.services.ask import NOT_FOUND, build_prompt, decide
from app.services.usage import add_tokens, release_question, reserve_question

router = APIRouter(tags=["ask"])


class AskIn(BaseModel):
    q: str = Field(min_length=1, max_length=1000)
    k: int = Field(default=5, ge=1, le=20)


class Source(BaseModel):
    document_id: uuid.UUID
    title: str
    position: int
    score: float


class AskOut(BaseModel):
    answer: str
    sources: list[Source]


@router.post("/ask", response_model=AskOut)
async def ask(
    body: AskIn,
    request: Request,
    session: AsyncSession = Depends(get_tenant_session),
    tenant_id: uuid.UUID = Depends(get_current_tenant_id),
    limiter=Depends(get_ask_limiter),
) -> AskOut:
    settings = get_settings()
    if body.k > settings.ask_max_k:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "k too large")
    ip = request.client.host if request.client else "unknown"
    try:
        await limiter.reserve(str(tenant_id), "", ip)
    except RateLimited as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "too many questions",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
    except LimiterUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable") from None
    if not await reserve_question(session, tenant_id, settings.monthly_question_limit):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "budget_exceeded")
    try:
        (vec,) = await request.app.state.embedder.embed([body.q])
    except EmbeddingError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "embedding provider failed") from None
    literal = "[" + ",".join(str(x) for x in vec) + "]"
    rows = (await session.execute(SEARCH_SQL, {"q": literal, "k": body.k})).all()
    hits = [Hit(document_id=r.document_id, title=r.title, position=r.position, content=r.content,
                score=float(r.score)) for r in rows]
    if not decide([h.score for h in hits], settings.ask_min_score):
        await release_question(session, tenant_id)
        return AskOut(answer=NOT_FOUND, sources=[])
    hits = [h for h in hits if h.score >= settings.ask_min_score]
    system, user = build_prompt(body.q, hits)
    try:
        answer = await request.app.state.llm.complete(system, user)
    except LLMError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "answer provider failed") from None
    usage = getattr(request.app.state.llm, "last_usage", None)
    if usage:
        await add_tokens(session, tenant_id, usage[0], usage[1])
    return AskOut(
        answer=answer,
        sources=[Source(document_id=h.document_id, title=h.title, position=h.position, score=h.score) for h in hits],
    )
