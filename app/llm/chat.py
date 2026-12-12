"""
Gemini chat adapter: complete answers and streamed answers.

This module owns Gemini request configuration, model fallback and retries.
Callers supply a prompt and receive an answer or a web search decision.
"""

import logging
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import TypeVar

from google.genai import types

from app.core.config import settings
from app.core.performance import Metrics, elapsed_ms, measure
from app.llm.client import get_llm_client
from app.llm.errors import LLMUnavailableError
from app.llm.policy import attempt_timeout, backoff, can_retry, describe

logger = logging.getLogger(__name__)
ResponseValue = TypeVar("ResponseValue")

WEB_SEARCH_TOOL = types.Tool(
    function_declarations=[
        types.FunctionDeclaration(
            name="web_search",
            description="Search the public web for missing, current, or hard-to-verify facts.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "query": types.Schema(
                        type=types.Type.STRING,
                        description="A concise public search query of at most 400 characters.",
                    ),
                },
                required=["query"],
            ),
        ),
        types.FunctionDeclaration(
            name="answer_without_search",
            description="Continue without a web search when the available information is sufficient or the question is limited to uploaded documents.",
        ),
    ],
)


@dataclass(frozen=True)
class GeneratedAnswer:
    """A finished answer plus the model that actually produced it."""

    text: str
    model: str


@dataclass(frozen=True)
class _SearchDecision:
    query: str | None


def _record_usage(metrics: Metrics, response: types.GenerateContentResponse) -> None:
    usage = response.usage_metadata
    if usage is None:
        return

    counts = {
        "prompt_tokens": usage.prompt_token_count,
        "output_tokens": usage.candidates_token_count,
        "thinking_tokens": usage.thoughts_token_count,
        "cached_tokens": usage.cached_content_token_count,
        "total_tokens": usage.total_token_count,
    }
    metrics.update({name: count for name, count in counts.items() if count is not None})


def _generation_config(
    system_instruction: str,
    timeout_seconds: int,
    tool: types.Tool | None = None,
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
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=settings.LLM_TEMPERATURE,
        http_options=types.HttpOptions(
            timeout=timeout_seconds * 1000,  # milliseconds
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    if tool is not None:
        config.tools = [tool]
        config.automatic_function_calling = types.AutomaticFunctionCallingConfig(disable=True)
        config.tool_config = types.ToolConfig(
            function_calling_config=types.FunctionCallingConfig(mode="ANY"),
        )
    return config


def _complete(
    prompt: str,
    system_instruction: str,
    read_response: Callable[[types.GenerateContentResponse], ResponseValue | None],
    *,
    tool: types.Tool | None = None,
) -> tuple[ResponseValue, str]:
    """Run one non-streaming generation with the configured retry and fallback policy."""
    chain = settings.llm_model_chain
    last_error: BaseException | None = None
    purpose = "web_search_decision" if tool is not None else "answer"

    for index, model in enumerate(chain):
        # Budget for this model only. When it runs out we move on to the
        # next one instead of waiting for a model that is clearly not
        # serving traffic.
        deadline = time.monotonic() + settings.LLM_MODEL_BUDGET

        for attempt in range(1, settings.LLM_MAX_ATTEMPTS + 1):
            try:
                with measure(
                    "gemini_attempt", purpose=purpose, model=model, model_index=index, attempt=attempt
                ) as metrics:
                    response = get_llm_client().models.generate_content(
                        model=model,
                        contents=prompt,
                        config=_generation_config(
                            system_instruction,
                            timeout_seconds=attempt_timeout(deadline),
                            tool=tool,
                        ),
                    )
                    _record_usage(metrics, response)
                    result = read_response(response)
                    if result is None:
                        metrics["outcome"] = "unusable"
            except Exception as exc:
                last_error = exc
                if not can_retry(exc, attempt, deadline):
                    break
                logger.warning(
                    "LLM model %s failed (%s); retrying",
                    model,
                    describe(exc),
                )
                with measure("gemini_retry_wait", purpose=purpose, model=model):
                    time.sleep(backoff(attempt))
                continue

            if result is not None:
                return result, model

            last_error = LLMUnavailableError(f"{model} returned no usable response")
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


def generate(prompt: str, system_instruction: str) -> GeneratedAnswer:
    """Wait for a complete answer, then return it with the model name."""
    text, model = _complete(
        prompt, system_instruction, lambda response: (response.text or "").strip() or None,
    )
    logger.info("generated answer using %s", model)
    return GeneratedAnswer(text=text, model=model)


def _read_search_decision(response: types.GenerateContentResponse) -> _SearchDecision | None:
    calls = response.function_calls or []
    if len(calls) != 1:
        return None

    call = calls[0]
    args = call.args or {}
    if call.name == "answer_without_search" and not args:
        return _SearchDecision(query=None)

    query = args.get("query")
    if call.name == "web_search" and isinstance(query, str):
        query = query.strip()
        if set(args) == {"query"} and 0 < len(query) <= 400:
            return _SearchDecision(query=query)
    return None


def choose_web_search(prompt: str, system_instruction: str) -> str | None:
    """Return the model's validated query when it requests a web search."""
    decision, model = _complete(
        prompt, system_instruction, _read_search_decision, tool=WEB_SEARCH_TOOL,
    )
    logger.info("web search decision from %s (search=%s)", model, decision.query is not None)
    return decision.query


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
                with measure(
                    "gemini_attempt", purpose="answer_stream", model=model,
                    model_index=index, attempt=attempt,
                ) as metrics:
                    started = time.perf_counter()
                    response_stream = get_llm_client().models.generate_content_stream(
                        model=model,
                        contents=prompt,
                        config=_generation_config(
                            system_instruction,
                            timeout_seconds=attempt_timeout(deadline),
                        ),
                    )

                    for event in response_stream:
                        _record_usage(metrics, event)
                        text = event.text
                        if not text:
                            continue

                        if not sent_any_token:
                            metrics["first_text_ms"] = elapsed_ms(started)
                            if on_model is not None:
                                on_model(model)
                            sent_any_token = True
                        yield text
                    if not sent_any_token:
                        metrics["outcome"] = "unusable"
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
                with measure("gemini_retry_wait", purpose="answer_stream", model=model):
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
