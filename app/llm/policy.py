"""
Retry and fallback policy for Gemini calls.

These helpers are deliberately separate from the request code in `chat.py`:
they answer one question each ("should we retry?", "how long should we
wait?") and are easier to test without a model or a network connection.
"""

import time

import httpx
from google.genai import errors

from app.core.config import settings

# HTTP codes that mean "this model cannot serve the request right now".
# They are model-specific (the model is overloaded, gone, or out of quota),
# so a DIFFERENT model may well answer. The pipeline moves on to the next
# model in the chain when it sees one of these.
MODEL_UNAVAILABLE_CODES = {404, 408, 429, 500, 502, 503, 504}


def is_model_failure(exc: BaseException) -> bool:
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


def describe(exc: BaseException) -> str:
    """A short, log-friendly description of what went wrong."""
    code = getattr(exc, "code", None)
    return f"{type(exc).__name__}({code}): {str(exc)[:200]}"


def backoff(attempt: int) -> float:
    """How long to wait before the next attempt on the SAME model."""
    delay = settings.LLM_RETRY_INITIAL_DELAY * (2 ** (attempt - 1))
    return min(delay, settings.LLM_RETRY_MAX_DELAY)


def attempt_timeout(deadline: float) -> int:
    """
    How long this attempt may take: the request timeout, capped by the time
    left in the current model's budget.
    """
    remaining = deadline - time.monotonic()
    return max(1, int(min(settings.LLM_REQUEST_TIMEOUT, remaining)))


def can_retry(exc: BaseException, attempt: int, deadline: float) -> bool:
    """
    Should the same model be tried again?

    Retrying is only useful for a transient failure, and only if there is
    still time left in this model's budget.
    """
    if not is_model_failure(exc):
        return False
    if attempt >= settings.LLM_MAX_ATTEMPTS:
        return False
    return time.monotonic() + backoff(attempt) < deadline
