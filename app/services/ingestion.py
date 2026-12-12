from typing import TypedDict

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.performance import measure, record_metrics
from app.llm.embeddings import embed_documents
from app.models.document import Document, DocumentChunk
from app.services.chunking import chunk_document
from app.services.parsing import parse_document


class IngestionResult(TypedDict):
    """What `ingest_document` returns to the API layer."""

    document_id: str
    filename: str
    chunks_created: int


def ingest_document(filename: str, file_bytes: bytes, db: Session) -> IngestionResult:
    """
    Full ingestion pipeline:

    file bytes
      -> text + section metadata (parse_document)
      -> recursive chunks, each with metadata (chunk_document)
      -> vectors                 (embed_documents, one batch call)
      -> database                (Document + DocumentChunk rows)

    The embedding call happens BEFORE any database write, so a failed API
    call leaves the database untouched. The commit is wrapped in a
    try/except so a failed insert rolls back cleanly.
    """
    with measure("document_parsing") as parsing:
        parsed = parse_document(filename, file_bytes)
        parsing["sections"] = len(parsed.sections)

    with measure("document_chunking") as chunking:
        chunks = chunk_document(parsed, filename=filename)
        chunking["chunks"] = len(chunks)
        if not chunks:
            raise ValueError("The document produced no text chunks.")

    # Metadata is on every Chunk before this point; only the text is embedded.
    with measure(
        "document_embedding",
        model=settings.EMBEDDING_MODEL,
        input_chunks=len(chunks),
        input_chars=sum(len(chunk.content) for chunk in chunks),
    ) as embedding_stage:
        embeddings = embed_documents([chunk.content for chunk in chunks])
        embedding_stage["vectors_returned"] = len(embeddings)

    with measure("document_storage"):
        try:
            document = Document(filename=filename)
            db.add(document)
            # flush() sends the INSERT and gives us document.id, without
            # committing yet. We need that id for the chunks' foreign key.
            db.flush()

            chunk_rows = [
                DocumentChunk(
                    document_id=document.id,
                    content=chunk.content,
                    chunk_index=chunk.metadata["chunk_index"],
                    chunk_metadata=chunk.metadata,
                    embedding=embedding,
                )
                for chunk, embedding in zip(chunks, embeddings)
            ]
            db.add_all(chunk_rows)
            db.commit()
            document_id = str(document.id)
        except Exception:
            db.rollback()
            raise

    record_metrics(chunks_stored=len(chunk_rows))
    return {
        "document_id": document_id,
        "filename": filename,
        "chunks_created": len(chunk_rows),
    }
