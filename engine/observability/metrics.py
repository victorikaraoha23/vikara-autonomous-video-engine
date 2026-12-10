"""Observability: lightweight in-process metrics for the production pipeline.

Tracks stage durations, LLM calls (with purpose attribution), scene render
times, and creative-QA outcomes. Aggregates are exposed via GET /v1/metrics
and every observation is emitted as a structured log event, so operators can
watch the pipeline from logs alone or scrape the snapshot endpoint.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator

logger = logging.getLogger(__name__)

MAX_SAMPLES_PER_KEY = 500

llm_purpose: ContextVar[str] = ContextVar("llm_purpose", default="unattributed")


def _observe(samples: dict, key: str, value: float) -> None:
    bucket = samples[key]
    bucket.append(value)
    if len(bucket) > MAX_SAMPLES_PER_KEY:
        del bucket[: len(bucket) - MAX_SAMPLES_PER_KEY]


def _summarise(samples: list[float]) -> dict:
    if not samples:
        return {"count": 0}
    return {
        "count": len(samples),
        "total_seconds": round(sum(samples), 3),
        "avg_seconds": round(sum(samples) / len(samples), 3),
        "max_seconds": round(max(samples), 3),
        "last_seconds": round(samples[-1], 3),
    }


class MetricsRegistry:
    """Thread-safe counters and duration samples for one process."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, int] = defaultdict(int)
        self._stages: dict[str, list[float]] = defaultdict(list)
        self._renders: dict[str, list[float]] = defaultdict(list)
        self._llm: dict[str, list[float]] = defaultdict(list)
        self._llm_tokens: dict[str, int] = defaultdict(int)
        self._llm_counts: dict[str, int] = defaultdict(int)
        self._qa: dict[str, int] = defaultdict(int)
        self._qa_scores: list[int] = []

    def reset(self) -> None:
        with self._lock:
            self.__init__()

    def counter(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self._counters[name] += amount
        logger.info("Metric counter", extra={"extra": {"metric": name, "amount": amount}})

    def observe_stage(self, stage: str, seconds: float, ok: bool = True) -> None:
        with self._lock:
            _observe(self._stages, f"{stage}:{'ok' if ok else 'error'}", seconds)
        logger.info(
            "Stage duration",
            extra={"extra": {"stage": stage, "seconds": round(seconds, 3), "ok": ok}},
        )

    def observe_render(self, renderer: str, seconds: float) -> None:
        with self._lock:
            _observe(self._renders, renderer, seconds)
        logger.info(
            "Scene render duration",
            extra={"extra": {"renderer": renderer, "seconds": round(seconds, 3)}},
        )

    def observe_llm(
        self,
        provider: str,
        model: str,
        seconds: float,
        tokens: int = 0,
        ok: bool = True,
        purpose: str | None = None,
    ) -> None:
        purpose = purpose or llm_purpose.get()
        key = f"{provider}/{model}/{purpose}/{'ok' if ok else 'error'}"
        with self._lock:
            _observe(self._llm, key, seconds)
            self._llm_counts[key] += 1
            self._llm_tokens[key] += max(0, tokens)
        logger.info(
            "LLM call",
            extra={
                "extra": {
                    "provider": provider,
                    "model": model,
                    "purpose": purpose,
                    "seconds": round(seconds, 3),
                    "tokens": tokens,
                    "ok": ok,
                }
            },
        )

    def observe_qa(self, outcome: str, overall: int | None = None) -> None:
        with self._lock:
            self._qa[outcome] += 1
            if overall is not None:
                self._qa_scores.append(overall)
                if len(self._qa_scores) > MAX_SAMPLES_PER_KEY:
                    del self._qa_scores[: len(self._qa_scores) - MAX_SAMPLES_PER_KEY]
        logger.info(
            "QA outcome",
            extra={"extra": {"outcome": outcome, "overall": overall}},
        )

    def snapshot(self) -> dict:
        with self._lock:
            scores = sorted(self._qa_scores)

            def percentile(values: list[int], fraction: float) -> int | None:
                if not values:
                    return None
                index = min(len(values) - 1, int(fraction * (len(values) - 1)))
                return values[index]

            return {
                "counters": dict(self._counters),
                "stages": {key: _summarise(v) for key, v in sorted(self._stages.items())},
                "renders": {key: _summarise(v) for key, v in sorted(self._renders.items())},
                "llm_calls": {
                    key: {
                        **_summarise(v),
                        "tokens_total": self._llm_tokens[key],
                    }
                    for key, v in sorted(self._llm.items())
                },
                "qa": {
                    "outcomes": dict(self._qa),
                    "reviews_scored": len(self._qa_scores),
                    "overall_p50": percentile(scores, 0.50),
                    "overall_p95": percentile(scores, 0.95),
                },
                "captured_at": time.time(),
            }


METRICS = MetricsRegistry()


@contextmanager
def stage_timer(stage: str) -> Iterator[None]:
    """Record the wall-clock duration of a pipeline stage, including failures."""
    start = time.perf_counter()
    failed = False
    try:
        yield
    except BaseException:
        failed = True
        raise
    finally:
        METRICS.observe_stage(stage, time.perf_counter() - start, ok=not failed)


@contextmanager
def llm_call(purpose: str) -> Iterator[None]:
    """Attribute any LLM calls made inside the block to a purpose."""
    token = llm_purpose.set(purpose)
    try:
        yield
    finally:
        llm_purpose.reset(token)


def timed_llm(
    provider,
    complete,  # noqa: ANN001 - zero-arg callable returning ProviderResponse
    purpose: str | None = None,
):
    """Call an LLM completion and record duration, tokens, and outcome."""
    start = time.perf_counter()
    try:
        response = complete()
    except Exception as exc:
        METRICS.observe_llm(
            getattr(provider, "name", "unknown"),
            getattr(provider, "model", "unknown"),
            time.perf_counter() - start,
            ok=False,
            purpose=purpose,
        )
        raise
    METRICS.observe_llm(
        getattr(provider, "name", "unknown"),
        getattr(provider, "model", "unknown"),
        time.perf_counter() - start,
        tokens=int((getattr(response, "usage", None) or {}).get("total_tokens", 0) or 0),
        ok=True,
        purpose=purpose,
    )
    return response
