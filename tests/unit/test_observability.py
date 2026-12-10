"""Observability tests: registry aggregation, timers, LLM attribution."""

from __future__ import annotations

import pytest

from engine.director.providers import ProviderResponse
from engine.observability.metrics import (
    METRICS,
    MetricsRegistry,
    llm_call,
    stage_timer,
    timed_llm,
)
from tests.helpers import FakeProvider


@pytest.fixture()
def registry():
    return MetricsRegistry()


class TestStages:
    def test_stage_timer_records_success(self, registry, monkeypatch):
        monkeypatch.setattr("engine.observability.metrics.METRICS", registry)
        with stage_timer("render"):
            pass
        snap = registry.snapshot()
        assert snap["stages"]["render:ok"]["count"] == 1
        assert snap["stages"]["render:ok"]["total_seconds"] >= 0

    def test_stage_timer_records_failure(self, registry, monkeypatch):
        monkeypatch.setattr("engine.observability.metrics.METRICS", registry)
        with pytest.raises(RuntimeError):
            with stage_timer("qa"):
                raise RuntimeError("boom")
        snap = registry.snapshot()
        assert snap["stages"]["qa:error"]["count"] == 1
        assert "qa:ok" not in snap["stages"]


class TestLlm:
    def test_timed_llm_records_tokens_and_purpose(self, registry, monkeypatch):
        monkeypatch.setattr("engine.observability.metrics.METRICS", registry)
        provider = FakeProvider(["ok"])
        with llm_call("storyboard"):
            response = timed_llm(provider, lambda: provider.complete("s", "p"), "creative_review")
        assert response.text == "ok"
        snap = registry.snapshot()
        key = next(k for k in snap["llm_calls"] if k.endswith("/creative_review/ok"))
        assert snap["llm_calls"][key]["count"] == 1
        assert snap["llm_calls"][key]["tokens_total"] == 42

    def test_purpose_contextvar_used_when_not_given(self, registry, monkeypatch):
        monkeypatch.setattr("engine.observability.metrics.METRICS", registry)
        provider = FakeProvider(["ok"])
        with llm_call("scene_repair"):
            registry.observe_llm("fake", "fake-1", 0.5)
        snap = registry.snapshot()
        assert any("scene_repair" in key for key in snap["llm_calls"])

    def test_timed_llm_records_failure_and_reraises(self, registry, monkeypatch):
        monkeypatch.setattr("engine.observability.metrics.METRICS", registry)
        provider = FakeProvider([RuntimeError("provider down")])
        with pytest.raises(RuntimeError):
            timed_llm(provider, lambda: provider.complete("s", "p"), "revision")
        snap = registry.snapshot()
        assert any(key.endswith("/revision/error") for key in snap["llm_calls"])

    def test_default_purpose_is_unattributed(self, registry, monkeypatch):
        monkeypatch.setattr("engine.observability.metrics.METRICS", registry)
        provider = FakeProvider(["ok"])
        timed_llm(provider, lambda: provider.complete("s", "p"))
        snap = registry.snapshot()
        assert any("/unattributed/ok" in key for key in snap["llm_calls"])


class TestQa:
    def test_outcomes_and_percentiles(self, registry):
        for score in (80, 90, 95):
            registry.observe_qa("accepted", score)
        registry.observe_qa("revised", 70)
        registry.observe_qa("human_review")
        snap = registry.snapshot()
        assert snap["qa"]["outcomes"] == {"accepted": 3, "revised": 1, "human_review": 1}
        assert snap["qa"]["reviews_scored"] == 4
        assert snap["qa"]["overall_p50"] in {80, 90}
        assert snap["qa"]["overall_p95"] >= 90


class TestSnapshot:
    def test_counters_and_renders(self, registry):
        registry.counter("jobs_completed", 2)
        registry.observe_render("remotion-4.0", 12.5)
        snap = registry.snapshot()
        assert snap["counters"]["jobs_completed"] == 2
        assert snap["renders"]["remotion-4.0"]["count"] == 1
        assert snap["renders"]["remotion-4.0"]["max_seconds"] == 12.5
        assert "captured_at" in snap

    def test_reset_clears_everything(self, registry):
        registry.counter("x")
        registry.observe_qa("accepted", 90)
        registry.reset()
        snap = registry.snapshot()
        assert snap["counters"] == {}
        assert snap["qa"]["reviews_scored"] == 0

    def test_singleton_available(self):
        assert isinstance(METRICS, MetricsRegistry)


class TestProviderResponse:
    def test_usage_missing_is_tolerated(self, registry, monkeypatch):
        monkeypatch.setattr("engine.observability.metrics.METRICS", registry)

        class BareProvider:
            name = "bare"
            model = "bare-1"

            def complete(self, system, prompt):
                return ProviderResponse(text="t", provider="bare", model="bare-1")

        timed_llm(BareProvider(), lambda: BareProvider().complete("s", "p"), "storyboard")
        snap = registry.snapshot()
        assert any("storyboard" in key for key in snap["llm_calls"])
