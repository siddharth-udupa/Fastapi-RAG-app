"""
Gemini chat adapter: complete answers and streamed answers.

This module owns everything provider-specific: model fallback, retries,
per-attempt timeouts, and the Gemini request configuration. Callers pass a
finished prompt and get back text, so they do not need to know that Gemini
(or any SDK) is involved.
"""

import logging
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from google.genai import types

from app.core.config import settings
from app.llm.client import get_llm_client
from app.llm.errors import LLMUnavailableError
from app.llm.policy import attempt_timeout, backoff, can_retry, describe

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GeneratedAnswer:
    """A finished answer plus the model that actually produced it."""

    text: str
    model: str


def _generation_config(
    system_instruction: str,
    timeout_seconds: int,
) -> types.GenerateContentConfig:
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
        system_instruction=system_instruction,
        temperature=settings.LLM_TEMPERATURE,
        http_options=types.HttpOptions(
            timeout=timeout_seconds * 1000,  # milliseconds
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )


def generate(prompt: str, system_instruction: str) -> GeneratedAnswer:
    """
    Non-streaming generation: wait for the full answer, then return it.

    Use this when you need the complete text (e.g. to save it, evaluate it,
    or return a JSON response with sources).

    If the primary model cannot serve the request, the next model in
    `settings.llm_model_chain` is tried. The user always gets an answer as
    long as ONE model is reachable.
    """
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
                    contents=prompt,
                    config=_generation_config(
                        system_instruction,
                        timeout_seconds=attempt_timeout(deadline),
                    ),
                )
            except Exception as exc:
                last_error = exc
                if not can_retry(exc, attempt, deadline):
                    break
                logger.warning(
                    "LLM model %s failed (%s); retrying",
                    model,
                    describe(exc),
                )
                time.sleep(backoff(attempt))
                continue

            text = (response.text or "").strip()
            if text:
                logger.info("generated answer using %s", model)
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
                describe(last_error) if last_error else "unknown",
                chain[index + 1],
            )

    raise LLMUnavailableError(
        "No Gemini model could answer the request. "
        f"Last error: {describe(last_error) if last_error else 'unknown'}"
    )


def stream(
    prompt: str,
    system_instruction: str,
    on_model: Callable[[str], None] | None = None,
) -> Iterator[str]:
    """
    Streaming generation: yield small text pieces as the model produces them.

    This function is a Python generator. It does not build a string and
    return it; it `yield`s tokens one at a time. FastAPI's StreamingResponse
    can send each token to the browser immediately.

    If a model fails BEFORE the first token, it is retried and then the next
    model in `settings.llm_model_chain` is used, so the stream still
    produces a full answer. If a model fails AFTER tokens were sent, the
    stream cannot be restarted (the text would be duplicated), so the error
    is raised and the caller reports it.

    `on_model` is called with the name of the model that is answering, so
    the caller can report the right model even when a fallback was used.
    """
    chain = settings.llm_model_chain
    last_error: BaseException | None = None

    for index, model in enumerate(chain):
        deadline = time.monotonic() + settings.LLM_MODEL_BUDGET
        attempt = 0

        while True:
            attempt += 1
            sent_any_token = False
            try:
                response_stream = get_llm_client().models.generate_content_stream(
                    model=model,
                    contents=prompt,
                    config=_generation_config(
                        system_instruction,
                        timeout_seconds=attempt_timeout(deadline),
                    ),
                )

                for event in response_stream:
                    # Some events carry no text (e.g. metadata). Skip those.
                    if not event.text:
                        continue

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

                if not can_retry(exc, attempt, deadline):
                    break

                logger.warning(
                    "LLM model %s failed to start (%s); retrying",
                    model,
                    describe(exc),
                )
                time.sleep(backoff(attempt))
                continue

            if sent_any_token:
                logger.info("streamed answer using %s", model)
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
                describe(last_error) if last_error else "unknown",
                chain[index + 1],
            )

    raise LLMUnavailableError(
        "No Gemini model could answer the request. "
        f"Last error: {describe(last_error) if last_error else 'unknown'}"
    )
