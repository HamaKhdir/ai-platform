import logging
import uuid

from arq.connections import RedisSettings
from sqlalchemy import text, update

from app.core.config import get_settings
from app.core.embedding import EmbeddingError
from app.core.filestore import FileStoreError
from app.models import Document
from app.services.extract import ExtractError, extract_docx, extract_pdf
from app.services.ingest import embed_pieces, store_chunks

logger = logging.getLogger(__name__)


class JobFailed(Exception):
    """Carries only a short, safe code: never document text."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def extract_text(name: str, data: bytes) -> str:
    try:
        if name.endswith(".docx"):
            return extract_docx(data)
        if name.endswith(".pdf"):
            return extract_pdf(data)
        return data.decode("utf-8")
    except ExtractError as exc:
        raise JobFailed(exc.code) from None
    except UnicodeDecodeError:
        raise JobFailed("unreadable") from None


async def _set_tenant(session, tenant_id: uuid.UUID) -> None:
    await session.execute(
        text("SELECT set_config('app.current_tenant', :t, true)"), {"t": str(tenant_id)}
    )


async def _mark_failed(factory, tenant_id: uuid.UUID, document_id: uuid.UUID, code: str) -> None:
    async with factory() as session:
        async with session.begin():
            await _set_tenant(session, tenant_id)
            await session.execute(
                update(Document).where(Document.id == document_id).values(status="failed", error=code)
            )


async def process_document(ctx: dict, document_id: str, tenant_id: str) -> None:
    factory, files, embedder = ctx["factory"], ctx["files"], ctx["embedder"]
    doc_id, ten_id = uuid.UUID(document_id), uuid.UUID(tenant_id)
    key = None
    try:
        async with factory() as session:
            async with session.begin():
                await _set_tenant(session, ten_id)
                doc = (await session.execute(
                    text("SELECT storage_key, source_type FROM documents WHERE id = :i"),
                    {"i": str(doc_id)},
                )).one_or_none()
        if doc is None or not doc.storage_key:
            return
        key = doc.storage_key
        data = await files.get(key)
        body = extract_text(f".{doc.source_type}", data)
        pieces, vectors = await embed_pieces(body, embedder)
        async with factory() as session:
            async with session.begin():
                await _set_tenant(session, ten_id)
                await store_chunks(session, ten_id, doc_id, pieces, vectors, embedder.model_name)
                await session.execute(update(Document).where(Document.id == doc_id).values(
                    status="ready", error=None, char_count=len(body)))
    except JobFailed as exc:
        await _mark_failed(factory, ten_id, doc_id, exc.code)
    except ValueError:
        await _mark_failed(factory, ten_id, doc_id, "no_text")
    except EmbeddingError:
        await _mark_failed(factory, ten_id, doc_id, "embedding_failed")
    except FileStoreError:
        await _mark_failed(factory, ten_id, doc_id, "storage_failed")
    finally:
        if key:
            try:
                await files.delete(key)
            except FileStoreError:
                logger.warning("could not delete a stored upload")


async def on_startup(ctx: dict) -> None:
    from app.core.factories import make_embedder, make_file_store
    from app.db.session import SessionLocal

    ctx["factory"] = SessionLocal
    ctx["files"] = make_file_store()
    ctx["embedder"] = make_embedder()


def _redis_settings() -> RedisSettings:
    s = get_settings()
    return RedisSettings(
        host=s.redis_host, port=s.redis_port, database=s.redis_db,
        password=s.redis_password.get_secret_value(),
    )


class WorkerSettings:
    functions = [process_document]
    on_startup = on_startup
    redis_settings = _redis_settings()
    max_jobs = 2
    job_timeout = 300
    max_tries = 2
