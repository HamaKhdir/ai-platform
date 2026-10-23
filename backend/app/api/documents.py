import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant_id, require_admin
from app.core.config import get_settings
from app.core.embedding import EmbeddingError
from app.services.ingest import ingest_document

router = APIRouter(prefix="/documents", tags=["documents"])
MAX_CHARS = get_settings().max_document_chars


class DocumentIn(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    text: str = Field(min_length=1, max_length=MAX_CHARS)


class DocumentOut(BaseModel):
    id: uuid.UUID


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def create_document(
    body: DocumentIn,
    request: Request,
    session: AsyncSession = Depends(require_admin),
    tenant_id: uuid.UUID = Depends(get_current_tenant_id),
) -> DocumentOut:
    embedder = request.app.state.embedder
    try:
        doc_id = await ingest_document(session, tenant_id, body.title, body.text, embedder)
    except EmbeddingError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "embedding provider failed") from None
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "document has no text") from None
    return DocumentOut(id=doc_id)
