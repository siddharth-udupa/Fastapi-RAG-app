from functools import cache
from math import isfinite
from operator import itemgetter
from threading import Lock
from time import perf_counter

from fastembed.rerank.cross_encoder import TextCrossEncoder

from app.core.performance import elapsed_ms, measure
from app.services.retrieval import RetrievedChunk

MODEL_NAME = "Xenova/ms-marco-MiniLM-L-6-v2"
BATCH_SIZE = 8
_model_load_lock = Lock()


@cache
def get_reranker() -> TextCrossEncoder:
    """Load the local ONNX model once per process."""
    return TextCrossEncoder(model_name=MODEL_NAME, threads=2)


def rerank_chunks(question: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """Score question-chunk pairs on the CPU and keep hybrid order for ties."""
    if not chunks:
        return []

    with measure("reranker_model", model=MODEL_NAME) as load:
        lock_started = perf_counter()
        with _model_load_lock:
            load["lock_wait_ms"] = elapsed_ms(lock_started)
            load["cold_load"] = get_reranker.cache_info().currsize == 0
            model = get_reranker()

    with measure("reranker_inference", batch_size=BATCH_SIZE) as inference:
        scores = list(
            model.rerank(question, [chunk.content for chunk in chunks], batch_size=BATCH_SIZE)
        )
        inference["pairs_scored"] = len(scores)
        finite_scores = [float(score) for score in scores if isfinite(score)]
        if finite_scores:
            inference.update(score_min=min(finite_scores), score_max=max(finite_scores))
    ranked = sorted(zip(scores, chunks, strict=True), key=itemgetter(0), reverse=True)
    return [chunk for _, chunk in ranked]
