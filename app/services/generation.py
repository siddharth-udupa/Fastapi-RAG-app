import logging
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import httpx
from google.genai import errors, types

from app.core.config import settings
from app.core.llm import get_llm_client
from app.services.prompts import build_user_prompt, system_prompt
from app.services.retrieval import RetrievedChunk

logger = logging.getLogger(__name__)

# HTTP codes that mean "this model cannot serve the request right now".
# They are model-specific (the model is overloaded, gone, or out of quota),
# so a DIFFERENT model may well answer. The pipeline moves on to the next
# model in the chain when it sees one of these.
MODEL_UNAVAILABLE_CODES = {404, 408, 429, 500, 502, 503, 504}


class LLMUnavailableError(RuntimeError):
    """
    Raised when no model in the chain could answer the question.

    The API turns this into a 502 with a readable message, so the user sees
    why there is no answer instead of an empty screen.
    """


@dataclass(frozen=True)
class GeneratedAnswer:
    """A finished answer plus the model that actually produced it."""

    text: str
    model: str


def _generation_config(has_context: bool, timeout_seconds: int) -> types.GenerateContentConfig:
    """
    Settings for ONE call to the Gemini API.

    The SDK's own retry loop is switched off here (`attempts=1`) on purpose.
    The SDK retries blindly and knows nothing about the other models in the
    chain, so a broken model would burn the whole request. The retry loop
    below does the same job but with a time budget per model, so a model
    that hangs is abandoned in favour of the next one.

    `timeout_seconds` is the time left in the current model's budget, so a
    single attempt can never outlive that budget.
    """
    return types.GenerateContentConfig(
        system_instruction=system_prompt(has_context),
        temperature=settings.LLM_TEMPERATURE,
        http_options=types.HttpOptions(
            timeout=timeout_seconds * 1000,  # milliseconds
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )


def _is_model_failure(exc: BaseException) -> bool:
    """
    Should the pipeline try the NEXT model after this failure?

    - 404 (model withdrawn), 429 (out of quota), 5xx (overloaded) and
      timeouts are specific to one model -> try another one.
    - 400 (malformed request), 401/403 (bad key) and friends fail on every
      model -> retrying elsewhere only wastes time.
    """
    if isinstance(exc, errors.APIError):
        return exc.code in MODEL_UNAVAILABLE_CODES
    # Transport-level problems (timeouts, connection resets) can hit any
    # model, so give the next one a chance.
    return isinstance(exc, httpx.HTTPError)


def _describe(exc: BaseException) -> str:
    """A short, log-friendly description of what went wrong."""
    code = getattr(exc, "code", None)
    return f"{type(exc).__name__}({code}): {str(exc)[:200]}"


def _backoff(attempt: int) -> float:
    """How long to wait before the next attempt on the SAME model."""
    delay = settings.LLM_RETRY_INITIAL_DELAY * (2 ** (attempt - 1))
    return min(delay, settings.LLM_RETRY_MAX_DELAY)


def _attempt_timeout(deadline: float) -> int:
    """
    How long this attempt may take: the request timeout, capped by the time
    left in the current model's budget.
    """
    remaining = deadline - time.monotonic()
    return max(1, int(min(settings.LLM_REQUEST_TIMEOUT, remaining)))


def _can_retry(exc: BaseException, attempt: int, deadline: float) -> bool:
    """
    Should the same model be tried again?

    Retrying is only useful for a transient failure, and only if there is
    still time left in this model's budget.
    """
    if not _is_model_failure(exc):
        return False
    if attempt >= settings.LLM_MAX_ATTEMPTS:
        return False
    return time.monotonic() + _backoff(attempt) < deadline


def generate_answer(question: str, chunks: list[RetrievedChunk]) -> GeneratedAnswer:
    """
    Non-streaming generation: wait for the full answer, then return it.

    Use this when you need the complete text (e.g. to save it, evaluate it,
    or return a JSON response with sources).

    The LLM is called even when `chunks` is empty: the no-context system
    prompt tells it to answer from general knowledge and say so.

    If the primary model cannot serve the request, the next model in
    `settings.llm_model_chain` is tried. The user always gets an answer as
    long as ONE model is reachable.
    """
    contents = build_user_prompt(question, chunks)
    chain = settings.llm_model_chain
    last_error: BaseException | None = None

    for index, model in enumerate(chain):
        # Budget for this model only. When it runs out we move on to the
        # next one instead of waiting for a model that is clearly not
        # serving traffic.
        deadline = time.monotonic() + settings.LLM_MODEL_BUDGET

        for attempt in range(1, settings.LLM_MAX_ATTEMPTS + 1):
            try:
                response = get_llm_client().models.generate_content(
                    model=model,
                    contents=contents,
                    config=_generation_config(
                        has_context=bool(chunks),
                        timeout_seconds=_attempt_timeout(deadline),
                    ),
                )
            except Exception as exc:
                last_error = exc
                if not _can_retry(exc, attempt, deadline):
                    break
                logger.warning(
                    "LLM model %s failed (%s); retrying",
                    model,
                    _describe(exc),
                )
                time.sleep(_backoff(attempt))
                continue

            text = (response.text or "").strip()
            if text:
                logger.info("generated answer with %d source(s) using %s", len(chunks), model)
                return GeneratedAnswer(text=text, model=model)

            # The model answered but produced no text (safety filter, or only
            # "thinking" parts). Another attempt would not help, so move on
            # to the next model.
            last_error = LLMUnavailableError(f"{model} returned an empty answer")
            break

        if index < len(chain) - 1:
            logger.warning(
                "LLM model %s unusable (%s); trying %s",
                model,
                _describe(last_error) if last_error else "unknown",
                chain[index + 1],
            )

    raise LLMUnavailableError(
        "No Gemini model could answer the request. "
        f"Last error: {_describe(last_error) if last_error else 'unknown'}"
    )


def stream_answer(
    question: str,
    chunks: list[RetrievedChunk],
    on_model: Callable[[str], None] | None = None,
) -> Iterator[str]:
    """
    Streaming generation: yield small text pieces as the model produces them.

    This function is a Python generator. It does not build a string and
    return it; it `yield`s tokens one at a time. FastAPI's StreamingResponse
    can send each token to the browser immediately.

    The LLM is called even when `chunks` is empty: the no-context system
    prompt tells it to answer from general knowledge and say so.

    If a model fails BEFORE the first token, it is retried and then the next
    model in `settings.llm_model_chain` is used, so the stream still
    produces a full answer. If a model fails AFTER tokens were sent, the
    stream cannot be restarted (the text would be duplicated), so the error
    is raised and the caller reports it.

    `on_model` is called with the name of the model that is answering, so
    the caller can report the right model even when a fallback was used.
    """
    contents = build_user_prompt(question, chunks)
    chain = settings.llm_model_chain
    last_error: BaseException | None = None

    for index, model in enumerate(chain):
        deadline = time.monotonic() + settings.LLM_MODEL_BUDGET
        attempt = 0

        while True:
            attempt += 1
            sent_any_token = False
            try:
                stream = get_llm_client().models.generate_content_stream(
                    model=model,
                    contents=contents,
                    config=_generation_config(
                        has_context=bool(chunks),
                        timeout_seconds=_attempt_timeout(deadline),
                    ),
                )

                for event in stream:
                    # Some events carry no text (e.g. metadata). Skip those.
                    if event.text:
                        if not sent_any_token and on_model is not None:
                            # Report the model as soon as it starts answering,
                            # so the caller knows which one is on the wire.
                            on_model(model)
                        sent_any_token = True
                        yield event.text
            except Exception as exc:
                last_error = exc

                if sent_any_token:
                    # Part of the answer is already on the wire. Switching
                    # models now would repeat that text, so let the error
                    # surface.
                    logger.exception("LLM stream failed after %s", model)
                    raise

                if not _can_retry(exc, attempt, deadline):
                    break

                logger.warning(
                    "LLM model %s failed to start (%s); retrying",
                    model,
                    _describe(exc),
                )
                time.sleep(_backoff(attempt))
                continue

            if sent_any_token:
                logger.info("streamed answer with %d source(s) using %s", len(chunks), model)
                return

            # The stream opened but produced no text. Same as an empty
            # answer: try the next model instead of ending the stream with
            # nothing.
            last_error = LLMUnavailableError(f"{model} streamed an empty answer")
            break

        if index < len(chain) - 1:
            logger.warning(
                "LLM model %s unusable (%s); trying %s",
                model,
                _describe(last_error) if last_error else "unknown",
                chain[index + 1],
            )

    raise LLMUnavailableError(
        "No Gemini model could answer the request. "
        f"Last error: {_describe(last_error) if last_error else 'unknown'}"
    )
