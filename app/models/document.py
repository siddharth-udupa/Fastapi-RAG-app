import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, Computed, DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import relationship

from app.core.config import settings
from app.core.db import Base


class Document(Base):
    """One uploaded file (the parent record)."""

    __tablename__ = "documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    filename = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # One document -> many chunks.
    # `cascade="all, delete-orphan"` means deleting a Document also deletes
    # its chunks, so embeddings never outlive the file they came from.
    chunks = relationship(
        "DocumentChunk",
        back_populates="document",
        cascade="all, delete-orphan",
    )


class DocumentChunk(Base):
    """
    One chunk of a document plus its embedding vector.

    This is the table pgvector searches. Each row is a "unit of meaning"
    that can be retrieved independently and pasted into the LLM prompt.

    Relationship: Document (1) -> DocumentChunk (many)
    """

    __tablename__ = "document_chunks"
    __table_args__ = (
        Index("ix_document_chunks_search_terms", "search_terms", postgresql_using="gin"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    content = Column(Text, nullable=False)
    # PostgreSQL maintains the term list for BM25 when chunk text changes.
    search_terms = Column(
        ARRAY(Text),
        Computed(
            "array_remove(regexp_split_to_array(lower(content), '[^[:alnum:]_]+'), '')",
            persisted=True,
        ),
        nullable=False,
    )
    chunk_index = Column(Integer, nullable=False)  # position inside the document

    # Metadata (source, file type, page/slide/sheet, ...) attached to the chunk
    # at split time and stored next to its vector for filtering and citations.
    # The attribute is named `chunk_metadata` because `metadata` is reserved
    # by SQLAlchemy's declarative base; the DB column is still "metadata".
    chunk_metadata = Column(
        "metadata",
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    # The vector must have the same size as the embedding model's output.
    # For gemini-embedding-2 that is 3072 floats.
    embedding = Column(Vector(settings.EMBEDDING_DIMENSIONS), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    document = relationship("Document", back_populates="chunks")
