from functools import cache
from operator import itemgetter
from threading import Lock

from fastembed.rerank.cross_encoder import TextCrossEncoder

from app.services.retrieval import RetrievedChunk

_model_load_lock = Lock()


@cache
def get_reranker() -> TextCrossEncoder:
    """Load the local ONNX model once per process."""
    return TextCrossEncoder(model_name="Xenova/ms-marco-MiniLM-L-6-v2", threads=2)


def rerank_chunks(question: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """Score question-chunk pairs on the CPU and keep hybrid order for ties."""
    if not chunks:
        return []

    with _model_load_lock:
        model = get_reranker()

    scores = model.rerank(question, [chunk.content for chunk in chunks], batch_size=8)
    ranked = sorted(zip(scores, chunks, strict=True), key=itemgetter(0), reverse=True)
    return [chunk for _, chunk in ranked]
