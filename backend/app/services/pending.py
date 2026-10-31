import contextlib
import uuid

from redis.exceptions import RedisError
from sqlalchemy import delete, text

from app.core.filestore import FileStoreError, make_key
from app.models import Document


class PendingError(Exception):
    """Queueing failed and everything was rolled back. Never carries file contents."""


async def _set_tenant(session, tenant_id: uuid.UUID) -> None:
    await session.execute(
        text("SELECT set_config('app.current_tenant', :t, true)"), {"t": str(tenant_id)}
    )


async def _discard(factory, files, tenant_id: uuid.UUID, doc_id: uuid.UUID, key: str | None) -> None:
    if key:
        with contextlib.suppress(FileStoreError):
            await files.delete(key)
    async with factory() as session:
        async with session.begin():
            await _set_tenant(session, tenant_id)
            await session.execute(delete(Document).where(Document.id == doc_id))


async def create_pending_document(
    factory, files, arq, tenant_id: uuid.UUID, title: str, source_type: str, raw: bytes
) -> uuid.UUID:
    async with factory() as session:
        async with session.begin():
            await _set_tenant(session, tenant_id)
            doc = Document(tenant_id=tenant_id, title=title, source_type=source_type, status="processing")
            session.add(doc)
            await session.flush()
            doc_id = doc.id
            key = make_key(tenant_id, doc_id)
            doc.storage_key = key
    try:
        await files.put(key, raw)
        job = await arq.enqueue_job("process_document", str(doc_id), str(tenant_id))
        if job is None:
            raise PendingError("job was not queued")
    except (FileStoreError, PendingError, OSError, RedisError):
        await _discard(factory, files, tenant_id, doc_id, key)
        raise PendingError("could not queue the document") from None
    return doc_id
