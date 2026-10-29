import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.chunking import split
from app.core.embedding import Embedder
from app.models import Chunk, Document

BATCH = 100


async def embed_pieces(
    text: str, embedder: Embedder, max_tokens: int = 500, overlap: int = 75
) -> tuple[list[str], list[list[float]]]:
    pieces = split(text, max_tokens, overlap)
    if not pieces:
        raise ValueError("document has no text")
    vectors: list[list[float]] = []
    for i in range(0, len(pieces), BATCH):  # all batches finish before any write
        vectors.extend(await embedder.embed(pieces[i : i + BATCH]))
    return pieces, vectors


async def store_chunks(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    pieces: list[str],
    vectors: list[list[float]],
    model_name: str,
) -> None:
    for i, (content, vec) in enumerate(zip(pieces, vectors, strict=True)):
        session.add(
            Chunk(
                tenant_id=tenant_id,
                document_id=document_id,
                position=i,
                content=content,
                embedding=vec,
                embedding_model=model_name,
            )
        )
    await session.flush()


async def ingest_document(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    title: str,
    text: str,
    embedder: Embedder,
    max_tokens: int = 500,
    overlap: int = 75,
    source_type: str | None = None,
) -> uuid.UUID:
    pieces, vectors = await embed_pieces(text, embedder, max_tokens, overlap)
    doc = Document(tenant_id=tenant_id, title=title, source_type=source_type, char_count=len(text))
    session.add(doc)
    await session.flush()
    await store_chunks(session, tenant_id, doc.id, pieces, vectors, embedder.model_name)
    return doc.id
