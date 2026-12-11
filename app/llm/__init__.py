"""
The only part of the app that talks to Gemini.

Everything under `app/llm` is an adapter around the `google-genai` library:
the client, the embedding calls, and the chat/streaming calls including
retries, timeouts and model fallback.

The rest of the application (`app/services`, `app/api`) imports the small
public surface below instead of the SDK, so swapping providers only means
rewriting this package.
"""

from app.llm.chat import GeneratedAnswer, choose_web_search, generate, stream
from app.llm.embeddings import embed_documents, embed_query
from app.llm.errors import LLMUnavailableError

__all__ = [
    "GeneratedAnswer",
    "LLMUnavailableError",
    "choose_web_search",
    "embed_documents",
    "embed_query",
    "generate",
    "stream",
]
