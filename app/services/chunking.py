"""Recursive chunking with metadata preserved on every chunk."""

from dataclasses import dataclass
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import settings
from app.services.parsing import ParsedDocument


@dataclass(frozen=True)
class Chunk:
    """One embedded unit: text plus the metadata it was created with."""

    content: str
    metadata: dict[str, Any]


def chunk_document(parsed: ParsedDocument, *, filename: str) -> list[Chunk]:
    """
    Split a parsed document with RecursiveCharacterTextSplitter.

    The splitter tries paragraph breaks, then sentences, then words, then
    characters — so chunks are semantically cleaner than fixed-size splits.
    Overlap keeps a sentence that lands on a boundary in at least one chunk.

    `create_documents()` attaches each section's metadata to every split it
    produces. We then add the global chunk index, so the chunk objects handed
    to the embedding call already carry all of their metadata.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP,
        length_function=len,
    )

    base_metadata: dict[str, Any] = {
        "source": filename,
        "file_type": parsed.file_type,
    }

    chunks: list[Chunk] = []
    for section in parsed.sections:
        if not section.text.strip():
            continue

        # LangChain copies this metadata onto every chunk it creates.
        documents = splitter.create_documents(
            [section.text],
            metadatas=[{**base_metadata, **section.metadata}],
        )
        for document in documents:
            metadata = {**document.metadata, "chunk_index": len(chunks)}
            chunks.append(Chunk(content=document.page_content, metadata=metadata))

    # Known once all sections have been split; still attached before embedding.
    for chunk in chunks:
        chunk.metadata["total_chunks"] = len(chunks)

    return chunks
