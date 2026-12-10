from app.services.rag import RagPipeline

# One pipeline for the whole app, shared across requests.
pipeline = RagPipeline()


def get_pipeline() -> RagPipeline:
    """
    FastAPI dependency that returns the app's RAG pipeline.

    Why a dependency instead of using the module-level object directly?
    - Tests can override it with `app.dependency_overrides[get_pipeline]`.
    - The default pipeline uses hybrid retrieval and local reranking. Both
      can be replaced when constructing a pipeline.
    """
    return pipeline
