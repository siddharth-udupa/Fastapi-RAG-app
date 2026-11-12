"""
Application-facing answer generation.

This module translates a question + retrieved chunks into prompts and
delegates the network call to `app.llm`. It deliberately contains no
Gemini-specific code: retries, timeouts and model fallback live in
`app/llm/chat.py`.
"""

from collections.abc import Callable, Iterator

from app.llm import GeneratedAnswer, generate, stream
from app.services.prompts import build_user_prompt, system_prompt
from app.services.retrieval import RetrievedChunk

__all__ = ["GeneratedAnswer", "generate_answer", "stream_answer"]


def generate_answer(question: str, chunks: list[RetrievedChunk]) -> GeneratedAnswer:
    """
    Non-streaming generation: wait for the full answer, then return it.

    The LLM is called even when `chunks` is empty: the no-context system
    prompt tells it to answer from general knowledge and say so.
    """
    return generate(
        prompt=build_user_prompt(question, chunks),
        system_instruction=system_prompt(has_context=bool(chunks)),
    )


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
    return stream(
        prompt=build_user_prompt(question, chunks),
        system_instruction=system_prompt(has_context=bool(chunks)),
        on_model=on_model,
    )
