from __future__ import annotations

import json

import httpx
import pytest

import engine.audio.tts as tts_module
from engine.audio.tts import (
    NarrationProviderConfigError,
    OpenAICompatibleNarration,
    build_narration_provider,
)
from engine.config import Settings


def _provider(handler) -> OpenAICompatibleNarration:
    return OpenAICompatibleNarration(
        base_url="https://tts.example.com/v1",
        api_key="sk-test",
        model="tts-1",
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )


def test_speak_success():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Authorization") == "Bearer sk-test"
        payload = json.loads(request.content.decode())
        assert payload["model"] == "tts-1"
        assert payload["voice"] == "alloy"
        assert str(request.url).endswith("/audio/speech")
        return httpx.Response(200, content=b"ID3audiobytes", headers={"content-type": "audio/mpeg"})

    result = _provider(handler).speak("Hello world", voice="alloy", speed=1.0)
    assert result.data == b"ID3audiobytes"
    assert result.model == "tts-1"
    assert result.voice == "alloy"


def test_retry_on_rate_limit_then_success(monkeypatch):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, text="slow down")
        return httpx.Response(200, content=b"audio")

    monkeypatch.setattr(tts_module.time, "sleep", lambda s: None)
    result = _provider(handler).speak("p", voice="alloy", speed=1.0)
    assert result.data == b"audio"
    assert calls["n"] == 2


def test_4xx_is_permanent():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text="forbidden")

    with pytest.raises(NarrationProviderConfigError):
        _provider(handler).speak("p", voice="alloy", speed=1.0)


def test_timeouts_exhaust_and_raise(monkeypatch):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        raise httpx.ConnectTimeout("timeout")

    monkeypatch.setattr(tts_module.time, "sleep", lambda s: None)
    with pytest.raises(tts_module.NarrationProviderError):
        _provider(handler).speak("p", voice="alloy", speed=1.0)
    assert calls["n"] == 3


def test_empty_payload_is_retryable(monkeypatch):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, content=b"")

    monkeypatch.setattr(tts_module.time, "sleep", lambda s: None)
    with pytest.raises(tts_module.NarrationProviderError):
        _provider(handler).speak("p", voice="alloy", speed=1.0)
    assert calls["n"] == 3


def _settings(**overrides) -> Settings:
    values = {
        "narration_provider": "openai_compatible",
        "narration_base_url": "https://tts.example.com/v1",
        "narration_model": "tts-1",
        "narration_api_key": "sk-test",
        "narration_timeout_seconds": 5,
    }
    values.update(overrides)
    return Settings(**values)


def test_build_provider_none_by_default(monkeypatch):
    monkeypatch.setenv("VIKARA_NARRATION_PROVIDER", "none")
    assert build_narration_provider(_settings(narration_provider="none")) is None


def test_build_provider_openai_compatible():
    provider = build_narration_provider(_settings())
    assert isinstance(provider, OpenAICompatibleNarration)
    assert provider.model == "tts-1"


def test_build_provider_unknown_rejected():
    with pytest.raises(NarrationProviderConfigError, match="Unknown narration provider"):
        build_narration_provider(_settings(narration_provider="elevenlabs"))


def test_build_provider_requires_model():
    with pytest.raises(NarrationProviderConfigError, match="requires a model"):
        build_narration_provider(_settings(narration_model=""))
