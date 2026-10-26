import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant_id, get_search_limiter, get_tenant_session
from app.core.embedding import EmbeddingError
from app.core.rate_limit import LimiterUnavailable, RateLimited

router = APIRouter(tags=["search"])


class Hit(BaseModel):
    document_id: uuid.UUID
    title: str
    position: int
    content: str
    score: float


SEARCH_SQL = text(
    "SELECT c.document_id, d.title, c.position, c.content, "
    "1 - (c.embedding <=> CAST(:q AS vector)) AS score "
    "FROM chunks c JOIN documents d ON d.id = c.document_id "
    "ORDER BY c.embedding <=> CAST(:q AS vector) LIMIT :k"
)


@router.get("/search", response_model=list[Hit])
async def search(
    request: Request,
    q: str = Query(min_length=1, max_length=1000),
    k: int = Query(default=5, ge=1, le=20),
    session: AsyncSession = Depends(get_tenant_session),
    tenant_id: uuid.UUID = Depends(get_current_tenant_id),
    limiter=Depends(get_search_limiter),
) -> list[Hit]:
    ip = request.client.host if request.client else "unknown"
    try:
        await limiter.reserve(str(tenant_id), "", ip)
    except RateLimited as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "too many searches",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
    except LimiterUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable") from None
    try:
        (vec,) = await request.app.state.embedder.embed([q])
    except EmbeddingError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "embedding provider failed") from None
    literal = "[" + ",".join(str(x) for x in vec) + "]"
    rows = (await session.execute(SEARCH_SQL, {"q": literal, "k": k})).all()
    return [Hit(document_id=r.document_id, title=r.title, position=r.position, content=r.content,
                score=float(r.score)) for r in rows]
