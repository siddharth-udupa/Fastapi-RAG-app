"""
Application-facing answer generation.

This module translates a question + retrieved chunks into prompts and
delegates the network call to `app.llm`. It deliberately contains no
Gemini-specific code: retries, timeouts and model fallback live in
`app/llm/chat.py`.
"""

import logging
from collections.abc import Callable, Iterator

from app.core.config import settings
from app.core.performance import measure, record_metrics
from app.llm import GeneratedAnswer, choose_web_search, generate, stream
from app.services.prompts import (
    WEB_SEARCH_UNVERIFIED_PROMPT,
    build_user_prompt,
    build_web_context,
    system_prompt,
    web_answer_prompt,
    web_search_decision_prompt,
)
from app.services.retrieval import RetrievedChunk
from app.services.web_search import WebSearchUnavailable, search_web

__all__ = ["GeneratedAnswer", "generate_answer", "stream_answer"]
logger = logging.getLogger(__name__)


def _prepare_answer_prompt(question: str, chunks: list[RetrievedChunk]) -> tuple[str, str]:
    prompt = build_user_prompt(question, chunks)
    instruction = system_prompt(has_context=bool(chunks))
    api_key = settings.TAVILY_API_KEY
    if not api_key:
        record_metrics(web_search="disabled")
        return prompt, instruction

    with measure("web_search_decision"):
        query = choose_web_search(prompt, web_search_decision_prompt())
    if query is None:
        record_metrics(web_search="skipped")
        return prompt, instruction

    record_metrics(web_search="requested")
    try:
        with measure("tavily_search") as search:
            results = search_web(query, api_key)
            search["results_returned"] = len(results)
    except WebSearchUnavailable as exc:
        logger.warning("%s", exc)
        record_metrics(web_search="unavailable")
        return prompt, f"{instruction}\n\n{WEB_SEARCH_UNVERIFIED_PROMPT}"

    if not results:
        record_metrics(web_search="empty")
        return prompt, f"{instruction}\n\n{WEB_SEARCH_UNVERIFIED_PROMPT}"

    record_metrics(web_search="used")
    return f"{prompt}\n\n{build_web_context(results)}", web_answer_prompt(bool(chunks))


def generate_answer(question: str, chunks: list[RetrievedChunk]) -> GeneratedAnswer:
    """Resolve optional web context and return the complete answer."""
    prompt, instruction = _prepare_answer_prompt(question, chunks)
    with measure("answer_generation", prompt_chars=len(prompt) + len(instruction)):
        result = generate(prompt=prompt, system_instruction=instruction)
    record_metrics(answer_model=result.model, answer_chars=len(result.text))
    return result


def stream_answer(
    question: str,
    chunks: list[RetrievedChunk],
    on_model: Callable[[str], None] | None = None,
) -> Iterator[str]:
    """
    Streaming generation: yield small text pieces as the model produces them.

    `on_model` receives the name of the model that actually answers, which
    may be a fallback rather than `settings.LLM_MODEL`.
    """
    prompt, instruction = _prepare_answer_prompt(question, chunks)
    with measure("answer_generation", prompt_chars=len(prompt) + len(instruction)):
        yield from stream(prompt=prompt, system_instruction=instruction, on_model=on_model)
