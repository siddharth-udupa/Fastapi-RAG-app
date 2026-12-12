from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.performance import measure
from app.llm.embeddings import embed_query

# BM25 treats each chunk as a document. Compute term frequency from the
# matching chunks and inverse document frequency over the searchable corpus.
# BM25 uses k1=1.2 and b=0.75. Reciprocal rank fusion uses k=60 so the
# cosine and BM25 rankings can be combined without comparing their scores.
HYBRID_SEARCH = text(
    """
    WITH query_terms AS (
        SELECT array_remove(
            regexp_split_to_array(lower(:question), '[^[:alnum:]_]+'), ''
        ) AS terms
    ),
    semantic_scores AS MATERIALIZED (
        SELECT id, NULLIF(
            1 - (embedding <=> CAST(:query_vector AS vector)), 'NaN'::double precision
        ) AS similarity
        FROM document_chunks
        WHERE embedding IS NOT NULL
    ),
    semantic_ranks AS (
        SELECT id, row_number() OVER (ORDER BY similarity DESC, id) AS rank
        FROM semantic_scores
        WHERE similarity >= :min_similarity
    ),
    corpus_stats AS (
        SELECT count(*) AS chunk_count, avg(cardinality(search_terms)) AS avg_length
        FROM document_chunks
        WHERE embedding IS NOT NULL
    ),
    term_frequencies AS (
        SELECT c.id, term, cardinality(c.search_terms) AS chunk_length,
               count(*) AS term_frequency
        FROM query_terms AS q
        JOIN document_chunks AS c ON c.search_terms && q.terms
        CROSS JOIN LATERAL unnest(c.search_terms) AS t(term)
        WHERE c.embedding IS NOT NULL AND t.term = ANY(q.terms)
        GROUP BY c.id, term
    ),
    term_stats AS (
        SELECT *, count(*) OVER (PARTITION BY term) AS document_frequency
        FROM term_frequencies
    ),
    keyword_scores AS (
        SELECT id, sum(
            ln(1 + (chunk_count - document_frequency + 0.5)
                / (document_frequency + 0.5))
            * (term_frequency * 2.2)
            / (term_frequency + 1.2 * (0.25 + 0.75 * chunk_length / avg_length))
        ) AS bm25
        FROM term_stats
        CROSS JOIN corpus_stats
        GROUP BY id
    ),
    keyword_ranks AS (
        SELECT id, row_number() OVER (ORDER BY bm25 DESC, id) AS rank
        FROM keyword_scores
    )
    SELECT c.id AS chunk_id, c.document_id, d.filename, c.content,
           c.chunk_index, c.metadata, coalesce(s.similarity, 0) AS similarity
    FROM semantic_ranks AS semantic
    FULL JOIN keyword_ranks AS keyword USING (id)
    JOIN semantic_scores AS s USING (id)
    JOIN document_chunks AS c USING (id)
    JOIN documents AS d ON d.id = c.document_id
    WHERE (jsonb_build_object('source', d.filename) || c.metadata) @> :metadata_filters
    ORDER BY coalesce(1.0 / (60 + semantic.rank), 0)
           + coalesce(1.0 / (60 + keyword.rank), 0) DESC,
             s.similarity DESC NULLS LAST, c.id
    LIMIT :top_k
    """
).bindparams(bindparam("metadata_filters", type_=JSONB))


@dataclass(frozen=True)
class RetrievedChunk:
    """
    A chunk returned by the retriever, plus the metadata the API needs.

    A dataclass is just a small typed container. Using it instead of a plain
    dict means editors/type-checkers know exactly which fields exist.
    """

    chunk_id: str
    document_id: str
    filename: str
    content: str
    chunk_index: int
    similarity: float
    metadata: dict[str, Any] = field(default_factory=dict)


def retrieve_chunks(
    *,
    question: str,
    db: Session,
    top_k: int = settings.TOP_K,
    min_similarity: float = settings.MIN_SIMILARITY,
    metadata_filters: dict[str, str | int] | None = None,
) -> list[RetrievedChunk]:
    """Fuse cosine and BM25 rankings, then filter before taking the top chunks."""
    with measure("query_embedding", model=settings.EMBEDDING_MODEL, input_chars=len(question)):
        query_vector = embed_query(question)

    with measure("hybrid_search") as search:
        rows = db.execute(
            HYBRID_SEARCH,
            {
                "question": question,
                "query_vector": str(query_vector),
                "min_similarity": min_similarity,
                "metadata_filters": metadata_filters or {},
                "top_k": top_k,
            },
        ).fetchall()
        search["rows_returned"] = len(rows)

    chunks = [
        RetrievedChunk(
            chunk_id=str(row.chunk_id),
            document_id=str(row.document_id),
            filename=row.filename,
            content=row.content,
            chunk_index=row.chunk_index,
            metadata=dict(row.metadata or {}),
            similarity=float(row.similarity),
        )
        for row in rows
    ]

    return chunks
