import json
import logging
from collections.abc import Iterator

from app.api.messages import LLM_REQUEST_FAILED_MESSAGE, LLM_UNAVAILABLE_MESSAGE
from app.core.config import settings
from app.core.performance import current_performance, elapsed_ms, record_metrics
from app.llm.errors import LLMUnavailableError
from app.schemas.query import SourceChunk
from app.services.rag import RagContext, RagPipeline

logger = logging.getLogger(__name__)


def sse_event(event: str, data: dict) -> str:
    """
    Format one Server-Sent Event (SSE).

    SSE is a tiny text protocol:
        event: token
        data: {"text": "Hello"}

        <blank line ends the event>

    The blank line is required. Browsers and libraries use it as a delimiter.
    """
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def stream_events(rag: RagPipeline, context: RagContext) -> Iterator[str]:
    """
    Stream the answer as SSE events:

      sources -> sent first, so the UI can render citations immediately
      token   -> one small piece of the answer, repeated many times
      done    -> marks the end of the stream
      error   -> sent if the LLM call fails mid-stream
    """
    yield sse_event(
        "sources",
        {
            "sources": [
                SourceChunk.from_retrieved(chunk).model_dump(mode="json")
                for chunk in context.chunks
            ],
            "used_context": context.has_context,
        },
    )

    # The model that ends up answering is not necessarily LLM_MODEL: if the
    # primary one is overloaded the pipeline falls back to the next model in
    # the chain, and we want to report the model that really produced the
    # answer.
    used_model = settings.LLM_MODEL
    performance = current_performance.get()
    text_events = answer_chars = 0

    def remember_model(name: str) -> None:
        nonlocal used_model
        used_model = name
        record_metrics(answer_model=name)

    try:
        for token in rag.stream(context, on_model=remember_model):
            if performance is not None:
                if not text_events:
                    performance.metrics["first_text_ms"] = elapsed_ms(performance.started)
                text_events += 1
                answer_chars += len(token)
                performance.metrics.update(text_events=text_events, answer_chars=answer_chars)
            yield sse_event("token", {"text": token})
    except LLMUnavailableError as exc:
        # Every model in the chain failed. Headers are already sent, so we
        # cannot change the HTTP status code; the `error` event lets the
        # client show a useful message instead.
        logger.error("All LLM models failed: %s", exc)
        record_metrics(stream_outcome="error", error_type=type(exc).__name__)
        yield sse_event("error", {"message": LLM_UNAVAILABLE_MESSAGE})
        return
    except Exception as exc:
        # Headers are already sent, so we cannot change the HTTP status code.
        # An `error` event lets the client show a useful message instead.
        logger.exception("LLM streaming failed")
        record_metrics(stream_outcome="error", error_type=type(exc).__name__)
        yield sse_event("error", {"message": LLM_REQUEST_FAILED_MESSAGE})
        return

    record_metrics(stream_outcome="ok")
    yield sse_event("done", {"model": used_model})
