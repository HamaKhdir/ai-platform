import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_tenant_id,
    get_current_user_id,
    get_documents_limiter,
    get_session_factory,
    require_admin,
)
from app.core.config import get_settings
from app.core.embedding import EmbeddingError
from app.core.filestore import FileStoreError
from app.core.rate_limit import LimiterUnavailable, RateLimited
from app.models import AuditLog, Document
from app.services.extract import ExtractError, extract_docx
from app.services.ingest import ingest_document
from app.services.pending import PendingError, create_pending_document

router = APIRouter(prefix="/documents", tags=["documents"])
logger = logging.getLogger(__name__)
MAX_CHARS = get_settings().max_document_chars
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_PDF_BYTES = 25 * 1024 * 1024
ALLOWED_SUFFIXES = (".txt", ".md", ".docx", ".pdf")


class DocumentIn(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    text: str = Field(min_length=1, max_length=MAX_CHARS)


class DocumentOut(BaseModel):
    id: uuid.UUID


class DocumentItem(BaseModel):
    id: uuid.UUID
    title: str
    source_type: str | None
    char_count: int | None
    created_at: datetime
    status: str
    error: str | None


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def create_document(
    body: DocumentIn,
    request: Request,
    session: AsyncSession = Depends(require_admin),
    tenant_id: uuid.UUID = Depends(get_current_tenant_id),
    limiter=Depends(get_documents_limiter),
) -> DocumentOut:
    ip = request.client.host if request.client else "unknown"
    try:
        await limiter.reserve(str(tenant_id), "", ip)
    except RateLimited as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "too many uploads",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
    except LimiterUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable") from None
    embedder = request.app.state.embedder
    try:
        doc_id = await ingest_document(session, tenant_id, body.title, body.text, embedder, source_type="text")
    except EmbeddingError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "embedding provider failed") from None
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "document has no text") from None
    return DocumentOut(id=doc_id)


async def _queue_pdf(request, factory, tenant_id, limiter, name, title, raw) -> JSONResponse:
    ip = request.client.host if request.client else "unknown"
    try:
        await limiter.reserve(str(tenant_id), "", ip)
    except RateLimited as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "too many uploads",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
    except LimiterUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable") from None
    final_title = (title.strip() or name.rsplit(".", 1)[0])[:500] or "Untitled"
    try:
        doc_id = await create_pending_document(
            factory, request.app.state.files, request.app.state.arq,
            tenant_id, final_title, "pdf", raw,
        )
    except PendingError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable") from None
    return JSONResponse({"id": str(doc_id)}, status_code=status.HTTP_202_ACCEPTED)


@router.post("/file", response_model=None, status_code=status.HTTP_201_CREATED)
async def upload_document_file(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(default="", max_length=500),
    session: AsyncSession = Depends(require_admin),
    tenant_id: uuid.UUID = Depends(get_current_tenant_id),
    limiter=Depends(get_documents_limiter),
    factory=Depends(get_session_factory),
) -> DocumentOut | JSONResponse:
    name = (file.filename or "").strip()
    if not name.lower().endswith(ALLOWED_SUFFIXES):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "unsupported file type")
    is_pdf = name.lower().endswith(".pdf")
    limit = MAX_PDF_BYTES if is_pdf else MAX_FILE_BYTES
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "file too large")
    if is_pdf:
        return await _queue_pdf(request, factory, tenant_id, limiter, name, title, raw)
    try:
        text = extract_docx(raw) if name.lower().endswith(".docx") else raw.decode("utf-8")
    except (UnicodeDecodeError, ExtractError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "file could not be read as text") from None
    if len(text) > MAX_CHARS:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "document too long")
    ip = request.client.host if request.client else "unknown"
    try:
        await limiter.reserve(str(tenant_id), "", ip)
    except RateLimited as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "too many uploads",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
    except LimiterUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable") from None
    final_title = (title.strip() or name.rsplit(".", 1)[0])[:500] or "Untitled"
    try:
        doc_id = await ingest_document(session, tenant_id, final_title, text, request.app.state.embedder,
            source_type=name.rsplit(".", 1)[-1].lower(),
        )
    except EmbeddingError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "embedding provider failed") from None
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "document has no text") from None
    return DocumentOut(id=doc_id)


@router.get("", response_model=list[DocumentItem])
async def list_documents(
    session: AsyncSession = Depends(require_admin),
) -> list[DocumentItem]:
    rows = (await session.execute(
        select(Document).order_by(Document.created_at.desc(), Document.id.desc()).limit(200)
    )).scalars().all()
    return [DocumentItem(
        id=d.id, title=d.title, source_type=d.source_type,
        char_count=d.char_count, created_at=d.created_at,
        status=d.status, error=d.error,
    ) for d in rows]


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    request: Request,
    document_id: uuid.UUID,
    session: AsyncSession = Depends(require_admin),
    user_id: uuid.UUID = Depends(get_current_user_id),
    tenant_id: uuid.UUID = Depends(get_current_tenant_id),
) -> None:
    result = await session.execute(
        delete(Document).where(Document.id == document_id).returning(Document.id, Document.title, Document.storage_key)
    )
    row = result.first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    session.add(AuditLog(tenant_id=tenant_id, user_id=user_id, action="document.delete",
                         target_id=row.id, target_title=row.title))
    files = getattr(request.app.state, "files", None)
    if row.storage_key and files is not None:
        try:
            await files.delete(row.storage_key)
        except FileStoreError:
            logger.warning("could not delete a stored upload")
