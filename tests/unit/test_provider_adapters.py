from __future__ import annotations

import json

import httpx
import pytest

import engine.director.providers as providers_module
from engine.config import Settings
from engine.director.providers import (
    AnthropicProvider,
    OpenAICompatibleProvider,
    ProviderConfigError,
    ProviderError,
    build_provider,
)


def _openai_transport(handler) -> httpx.MockTransport:
    return httpx.MockTransport(handler)


def _openai_body(text: str) -> dict:
    return {
        "model": "test-model",
        "choices": [{"message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }


def _anthropic_body(text: str) -> dict:
    return {
        "model": "test-model",
        "content": [{"type": "text", "text": text}],
        "usage": {"input_tokens": 10, "output_tokens": 5},
    }


def test_openai_compatible_success():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("Authorization")
        seen["payload"] = json.loads(request.content.decode())
        return httpx.Response(200, json=_openai_body("hello plan"))

    provider = OpenAICompatibleProvider(
        api_key="sk-test", model="test-model",
        transport=_openai_transport(handler),
    )
    response = provider.complete("system", "prompt")
    assert response.text == "hello plan"
    assert response.provider == "openai_compatible"
    assert response.model == "test-model"
    assert response.usage["completion_tokens"] == 5
    assert seen["url"].endswith("/chat/completions")
    assert seen["auth"] == "Bearer sk-test"
    assert seen["payload"]["messages"][0]["role"] == "system"


def test_anthropic_success():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-api-key") == "ak-test"
        assert request.headers.get("anthropic-version")
        payload = json.loads(request.content.decode())
        assert payload["system"] == "system"
        return httpx.Response(200, json=_anthropic_body("hello plan"))

    provider = AnthropicProvider(
        api_key="ak-test", model="test-model",
        transport=httpx.MockTransport(handler),
    )
    response = provider.complete("system", "prompt")
    assert response.text == "hello plan"
    assert response.provider == "anthropic"


def test_retry_on_rate_limit_then_success(monkeypatch):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, text="rate limited")
        return httpx.Response(200, json=_openai_body("recovered"))

    monkeypatch.setattr(providers_module.time, "sleep", lambda seconds: None)
    provider = OpenAICompatibleProvider(
        api_key="sk-test", model="test-model",
        transport=httpx.MockTransport(handler),
    )
    assert provider.complete("s", "p").text == "recovered"
    assert calls["n"] == 2


def test_retry_exhausted_on_server_errors(monkeypatch):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(503, text="unavailable")

    monkeypatch.setattr(providers_module.time, "sleep", lambda seconds: None)
    provider = OpenAICompatibleProvider(
        api_key="sk-test", model="test-model",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError, match="503"):
        provider.complete("s", "p")
    assert calls["n"] == providers_module.PROVIDER_ATTEMPTS


def test_client_error_is_permanent_and_not_retried(monkeypatch):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(401, text="bad key")

    monkeypatch.setattr(providers_module.time, "sleep", lambda seconds: None)
    provider = OpenAICompatibleProvider(
        api_key="sk-test", model="test-model",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderConfigError, match="401"):
        provider.complete("s", "p")
    assert calls["n"] == 1


def test_timeout_is_retryable(monkeypatch):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        raise httpx.ConnectTimeout("timed out", request=request)

    monkeypatch.setattr(providers_module.time, "sleep", lambda seconds: None)
    provider = OpenAICompatibleProvider(
        api_key="sk-test", model="test-model",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError, match="timed out"):
        provider.complete("s", "p")
    assert calls["n"] == providers_module.PROVIDER_ATTEMPTS


def test_missing_key_is_config_error():
    with pytest.raises(ProviderConfigError):
        OpenAICompatibleProvider(api_key="", model="m")
    with pytest.raises(ProviderConfigError):
        AnthropicProvider(api_key="k", model="")


def test_build_provider_variants():
    assert build_provider(Settings(director_provider="none")) is None
    with pytest.raises(ProviderConfigError):
        build_provider(Settings(director_provider="openai_compatible"))
    with pytest.raises(ProviderConfigError):
        build_provider(Settings(director_provider="telepathy"))
    provider = build_provider(
        Settings(
            director_provider="openai_compatible",
            director_api_key="sk",
            director_model="m",
            director_base_url="https://example.com/v1",
        )
    )
    assert provider.model == "m"
