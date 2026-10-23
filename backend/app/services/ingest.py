import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.chunking import split
from app.core.embedding import Embedder
from app.models import Chunk, Document


async def ingest_document(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    title: str,
    text: str,
    embedder: Embedder,
    max_tokens: int = 500,
    overlap: int = 75,
) -> uuid.UUID:
    pieces = split(text, max_tokens, overlap)
    if not pieces:
        raise ValueError("document has no text")
    vectors = await embedder.embed(pieces)  # fails before anything is written
    doc = Document(tenant_id=tenant_id, title=title)
    session.add(doc)
    await session.flush()
    for i, (content, vec) in enumerate(zip(pieces, vectors, strict=True)):
        session.add(
            Chunk(
                tenant_id=tenant_id,
                document_id=doc.id,
                position=i,
                content=content,
                embedding=vec,
                embedding_model=embedder.model_name,
            )
        )
    await session.flush()
    return doc.id
