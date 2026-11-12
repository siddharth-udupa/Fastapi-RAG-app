class LLMUnavailableError(RuntimeError):
    """
    Raised when no model in the chain could answer the question.

    The API turns this into a 502 with a readable message, so the user sees
    why there is no answer instead of an empty screen.
    """
