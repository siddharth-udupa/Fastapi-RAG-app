from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.generation import generate_answer, stream_answer
from app.services.reranking import rerank_chunks
from app.services.retrieval import RetrievedChunk, retrieve_chunks

RETRIEVAL_CANDIDATES = 20
MAX_CONTEXT_CHUNKS = 5


class Retriever(Protocol):
    """Turn a question and optional metadata filters into ranked chunks."""

    def __call__(
        self,
        *,
        question: str,
        db: Session,
        top_k: int,
        min_similarity: float,
        metadata_filters: dict[str, str | int] | None = None,
    ) -> list[RetrievedChunk]: ...


@dataclass(frozen=True)
class RagContext:
    """Everything retrieval produced for one question."""

    question: str
    chunks: list[RetrievedChunk]

    @property
    def has_context(self) -> bool:
        return len(self.chunks) > 0


@dataclass(frozen=True)
class RagAnswer:
    """A finished (non-streaming) answer and the context that produced it."""

    answer: str
    context: RagContext
    model: str


class RagPipeline:
    """
    The complete RAG workflow, split into two readable stages:

        prepare()  -> embed the question + retrieve, rerank and select chunks
        answer()   -> build the prompt + call the LLM (non-streaming)
        stream()   -> build the prompt + call the LLM (streaming)

    Why a class instead of one big function?
    - The retriever is injected in the constructor, so it can be swapped
      in tests or to try a different retrieval strategy.
    - Advanced stages (query rewriting, reranking, filtering) belong inside
      `prepare()`. Nothing else in the app needs to change when you add them.

    Why two dataclasses?
    - `RagContext` is retrieval output. It can be inspected, logged, cached,
      or fed to an evaluator without calling the LLM.
    - `RagAnswer` keeps the answer and its sources together, which is what
      the API needs to build a response with citations.
    """

    def __init__(
        self,
        retriever: Retriever = retrieve_chunks,
        min_similarity: float = settings.MIN_SIMILARITY,
        reranker: Callable[[str, list[RetrievedChunk]], list[RetrievedChunk]] = rerank_chunks,
    ) -> None:
        self._retriever = retriever
        self._min_similarity = min_similarity
        self._reranker = reranker

    def prepare(
        self,
        question: str,
        db: Session,
        top_k: int = settings.TOP_K,
        metadata_filters: dict[str, str | int] | None = None,
    ) -> RagContext:
        """Retrieve filtered candidates and select the highest-scoring chunks."""
        # Existing injected retrievers can still handle unfiltered requests.
        filters = {"metadata_filters": metadata_filters} if metadata_filters else {}
        candidates = self._retriever(
            question=question,
            db=db,
            top_k=RETRIEVAL_CANDIDATES,
            min_similarity=self._min_similarity,
            **filters,
        )
        ranked_chunks = self._reranker(question, candidates)
        context_limit = min(top_k, MAX_CONTEXT_CHUNKS)
        return RagContext(question=question, chunks=ranked_chunks[:context_limit])

    def answer(self, context: RagContext) -> RagAnswer:
        """Stage 2: context -> prompt -> full LLM answer."""
        generated = generate_answer(context.question, context.chunks)
        return RagAnswer(
            answer=generated.text,
            context=context,
            model=generated.model,
        )

    def stream(
        self,
        context: RagContext,
        on_model: Callable[[str], None] | None = None,
    ) -> Iterator[str]:
        """Stage 2 (streaming): context -> prompt -> tokens."""
        return stream_answer(context.question, context.chunks, on_model=on_model)
