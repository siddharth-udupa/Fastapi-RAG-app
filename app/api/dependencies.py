from app.services.rag import RagPipeline

# One pipeline for the whole app. The retriever and generator are stateless,
# so sharing this object across requests is safe.
pipeline = RagPipeline()


def get_pipeline() -> RagPipeline:
    """
    FastAPI dependency that returns the app's RAG pipeline.

    Why a dependency instead of using the module-level object directly?
    - Tests can override it with `app.dependency_overrides[get_pipeline]`.
    - To use a hybrid retriever in production, change ONE line here:
          return RagPipeline(retriever=HybridRetriever())
      No endpoint code changes.
    """
    return pipeline
