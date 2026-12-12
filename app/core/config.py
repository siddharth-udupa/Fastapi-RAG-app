from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    All configuration lives here and is loaded from the `.env` file.

    Pydantic validates these values once, at startup. If a required value
    (like DATABASE_URL) is missing, the app fails immediately instead of
    crashing later in the middle of a request.
    """

    # --- Required secrets / connections ---------------------------------
    DATABASE_URL: SecretStr
    GEMINI_API_KEY: SecretStr

    # Web search is available when a Tavily key is configured.
    TAVILY_API_KEY: SecretStr | None = None

    AUTH_COOKIE_SECURE: bool = True

    PERFORMANCE_LOG_ENABLED: bool = True
    PERFORMANCE_LOG_PATH: str = "logs/performance.jsonl"

    # --- Ingestion (how we split documents) -----------------------------
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 200

    # --- Retrieval ------------------------------------------------------
    # Default number of reranked chunks to send to Gemini, capped at five.
    TOP_K: int = 5

    # Minimum cosine similarity for semantic matches. BM25 can still return
    # exact keyword matches below this threshold.
    MIN_SIMILARITY: float = 0.0

    # --- Models ----------------------------------------------------------
    # gemini-embedding-2 returns 3072-dimensional vectors.
    EMBEDDING_MODEL: str = "gemini-embedding-2"
    EMBEDDING_DIMENSIONS: int = 3072
    LLM_MODEL: str = "gemini-3.6-flash"

    # Low temperature = more factual / less creative. Good default for RAG.
    LLM_TEMPERATURE: float = 0.2

    # --- LLM reliability --------------------------------------------------
    # Gemini models come and go, and a single model can be overloaded (503)
    # or out of quota (429) while the others still work. The pipeline tries
    # LLM_MODEL first and then walks down this list until one answers.
    # Keep a few models in the list: quota is counted per model, so a
    # broader chain means a higher chance that one of them can serve.
    LLM_FALLBACK_MODELS: str = (
        "gemini-3.5-flash,gemini-3-flash-preview,gemini-3.5-flash-lite"
    )

    # How many times ONE model is tried after a transient failure
    # (429/5xx/timeout) before the pipeline moves to the next model.
    LLM_MAX_ATTEMPTS: int = 2

    # Backoff between those attempts, in seconds.
    LLM_RETRY_INITIAL_DELAY: float = 1.0
    LLM_RETRY_MAX_DELAY: float = 4.0

    # Hard limit for one HTTP attempt to the Gemini API, in seconds. Without
    # it a model that accepts the connection but never answers would block
    # the request forever.
    LLM_REQUEST_TIMEOUT: int = 45

    # How long the pipeline is willing to spend on ONE model (all of its
    # attempts together) before moving on to the next one. This is what
    # keeps a slow or broken model from eating the whole request.
    LLM_MODEL_BUDGET: int = 45

    # --- CORS (frontend origins allowed to call the API directly) -------
    # Comma-separated list. The Vite dev server defaults to port 5173.
    # Add your deployed frontend origin here if it is not served by FastAPI.
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origins(self) -> list[str]:
        """Turn the comma-separated setting into the list FastAPI expects."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def llm_model_chain(self) -> list[str]:
        """
        The models to try, in order: the primary one first, then the
        fallbacks. Duplicates are removed so a model is never called twice.
        """
        chain = [self.LLM_MODEL]
        for model in self.LLM_FALLBACK_MODELS.split(","):
            name = model.strip()
            if name and name not in chain:
                chain.append(name)
        return chain

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


# One shared Settings instance for the whole app.
# Import this everywhere instead of reading os.environ manually.
settings = Settings()
