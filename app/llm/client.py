from functools import lru_cache

from google import genai
from google.genai import types

from app.core.config import settings

# HTTP statuses that mean "this might work if you try again", as opposed to
# "your request was wrong". The SDK retries these; everything else fails fast.
RETRYABLE_STATUS_CODES = [408, 429, 500, 502, 503, 504]


@lru_cache(maxsize=1)
def get_llm_client() -> genai.Client:
    """
    Return the one shared Gemini client for the whole application.

    Why cache it?
    - Creating a client opens HTTP connection pools and re-reads credentials.
      Doing that on every request wastes time.
    - `lru_cache(maxsize=1)` means: call this function as often as you like,
      but the body only runs once. Every later call returns the same object.

    Both embeddings (`app/llm/embeddings.py`) and chat completions
    (`app/llm/chat.py`) use this same client.

    Why the retry options?
    The SDK does NOT retry by default: without `retry_options` a single
    `503 UNAVAILABLE` ("this model is currently experiencing high demand")
    aborts the request, and the user gets no answer at all. With them, a
    transient overload is retried a few times with exponential backoff.

    The chat completions override these options per request (see
    `app/llm/chat.py`) because they need to try several models in turn; the
    settings here are what the embedding calls use.

    Why the timeout?
    Some models accept the connection and then never answer. Without a
    timeout the request would hang forever. For streamed responses the
    timeout applies to the gap between two chunks, so a long but healthy
    answer is not cut short.
    """
    http_options = types.HttpOptions(
        timeout=settings.LLM_REQUEST_TIMEOUT * 1000,  # milliseconds
        retry_options=types.HttpRetryOptions(
            attempts=settings.LLM_MAX_ATTEMPTS,
            initial_delay=settings.LLM_RETRY_INITIAL_DELAY,
            max_delay=settings.LLM_RETRY_MAX_DELAY,
            http_status_codes=RETRYABLE_STATUS_CODES,
        ),
    )

    return genai.Client(
        api_key=settings.GEMINI_API_KEY.get_secret_value(),
        http_options=http_options,
    )
