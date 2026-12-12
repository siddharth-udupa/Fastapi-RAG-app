import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.dependencies import get_pipeline
from app.api.messages import (
    LLM_REQUEST_FAILED_MESSAGE,
    LLM_UNAVAILABLE_MESSAGE,
    RETRIEVAL_FAILED_MESSAGE,
)
from app.api.sse import stream_events
from app.core.db import get_db
from app.core.performance import record_metrics
from app.llm.errors import LLMUnavailableError
from app.schemas.query import QueryRequest, QueryResponse, SourceChunk
from app.services.rag import RagContext, RagPipeline

logger = logging.getLogger(__name__)
router = APIRouter()


def _prepare_context(
    rag: RagPipeline,
    request: QueryRequest,
    db: Session,
) -> RagContext:
    """
    Retrieve and rerank context before streaming starts, so failures can
    still return a normal HTTP 502 response.
    """
    try:
        return rag.prepare(
            question=request.question,
            db=db,
            top_k=request.top_k,
            metadata_filters=request.metadata_filters.model_dump(exclude_none=True),
        )
    except Exception as exc:
        record_metrics(error_type=type(exc).__name__)
        logger.exception("Context preparation failed")
        raise HTTPException(
            status_code=502,
            detail=RETRIEVAL_FAILED_MESSAGE,
        ) from exc


@router.post("", response_model=QueryResponse)
def query_documents(
    request: QueryRequest,
    db: Session = Depends(get_db),
    rag: RagPipeline = Depends(get_pipeline),
) -> QueryResponse:
    """
    Ask a question. Returns the full answer as JSON, plus sources.

    This endpoint is deliberately synchronous (`def`, not `async def`).
    The Gemini SDK and SQLAlchemy both make blocking calls. FastAPI runs
    sync endpoints in a worker thread, which keeps the event loop free.
    Marking it `async def` without `await`-friendly clients would block
    every other request while the LLM is thinking.
    """
    context = _prepare_context(rag, request, db)

    try:
        result = rag.answer(context)
    except LLMUnavailableError as exc:
        record_metrics(error_type=type(exc).__name__)
        logger.error("All LLM models failed: %s", exc)
        raise HTTPException(
            status_code=502,
            detail=LLM_UNAVAILABLE_MESSAGE,
        ) from exc
    except Exception as exc:
        record_metrics(error_type=type(exc).__name__)
        logger.exception("LLM generation failed")
        raise HTTPException(
            status_code=502,
            detail=LLM_REQUEST_FAILED_MESSAGE,
        ) from exc

    return QueryResponse(
        answer=result.answer,
        sources=[SourceChunk.from_retrieved(c) for c in result.context.chunks],
        used_context=result.context.has_context,
        model=result.model,
    )


@router.post("/stream")
def stream_query_documents(
    request: QueryRequest,
    db: Session = Depends(get_db),
    rag: RagPipeline = Depends(get_pipeline),
) -> StreamingResponse:
    """
    Ask a question and stream the answer token by token (SSE).

    Retrieval happens before the response starts, so the client receives
    the sources before the first token. If retrieval finds nothing, the
    LLM is still called with the no-context prompt.
    """
    context = _prepare_context(rag, request, db)

    return StreamingResponse(
        stream_events(rag, context),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # disable proxy buffering (nginx)
        },
    )
