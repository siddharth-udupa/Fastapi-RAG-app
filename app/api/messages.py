"""
User-facing error messages for the query endpoints.

The raw upstream error is logged, not returned: it is either useless
("high demand") or confusing ("model not found") for the person asking the
question.
"""

LLM_UNAVAILABLE_MESSAGE = (
    "The language model is temporarily unavailable and could not answer. "
    "Please try again in a moment."
)

LLM_REQUEST_FAILED_MESSAGE = "The language model request failed."

RETRIEVAL_FAILED_MESSAGE = "Failed to retrieve relevant documents."
