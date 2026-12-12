"""Collect timings and numeric work counters for one request."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from time import perf_counter

Metrics = dict[str, str | int | float | bool | None]


def elapsed_ms(start: float) -> float:
    return round((perf_counter() - start) * 1000, 2)


@dataclass
class RequestPerformance:
    started: float = field(default_factory=perf_counter)
    metrics: Metrics = field(default_factory=dict)
    stages: list[Metrics] = field(default_factory=list)


current_performance: ContextVar[RequestPerformance | None] = ContextVar(
    "current_performance", default=None
)


def record_metrics(**metrics: str | int | float | bool | None) -> None:
    request = current_performance.get()
    if request is not None:
        request.metrics.update(metrics)


@contextmanager
def measure(stage: str, **metrics: str | int | float | bool | None) -> Iterator[Metrics]:
    request = current_performance.get()
    if request is None:
        yield metrics
        return

    metrics.update(stage=stage, outcome="incomplete")
    request.stages.append(metrics)
    started = perf_counter()
    try:
        yield metrics
    except GeneratorExit:
        metrics["outcome"] = "cancelled"
        raise
    except BaseException as exc:
        metrics.update(outcome="error", error_type=type(exc).__name__)
        raise
    else:
        if metrics["outcome"] == "incomplete":
            metrics["outcome"] = "ok"
    finally:
        metrics["duration_ms"] = elapsed_ms(started)
