from __future__ import annotations

import base64
import json

import httpx
import pytest

import engine.assets.imagegen as imagegen_module
from engine.assets.imagegen import (
    GeneratedImage,
    ImageProvider,
    ImageProviderConfigError,
    ImageProviderError,
    build_image_provider,
)
from engine.config import Settings


def _image_body(png_b64: str) -> dict:
    return {"data": [{"b64_json": png_b64}], "usage": {"total_tokens": 1}}


def _tiny_png_b64() -> str:
    return base64.b64encode(b"\x89PNG\r\n\x1a\nfakepngbytes").decode()


def test_generate_success():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Authorization") == "Bearer sk-test"
        payload = json.loads(request.content.decode())
        assert payload["response_format"] == "b64_json"
        assert str(request.url).endswith("/images/generations")
        return httpx.Response(200, json=_image_body(_tiny_png_b64()))

    provider = ImageProvider(
        api_key="sk-test", model="img-1", transport=httpx.MockTransport(handler)
    )
    result = provider.generate("a red cube")
    assert isinstance(result, GeneratedImage)
    assert result.data.startswith(b"\x89PNG")
    assert result.provider == "openai_compatible"


def test_retry_on_rate_limit_then_success(monkeypatch):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, text="slow down")
        return httpx.Response(200, json=_image_body(_tiny_png_b64()))

    monkeypatch.setattr(imagegen_module.time, "sleep", lambda s: None)
    provider = ImageProvider(
        api_key="sk-test", model="img-1", transport=httpx.MockTransport(handler)
    )
    assert provider.generate("p").data.startswith(b"\x89PNG")
    assert calls["n"] == 2


def test_client_error_permanent(monkeypatch):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(403, text="forbidden")

    monkeypatch.setattr(imagegen_module.time, "sleep", lambda s: None)
    provider = ImageProvider(
        api_key="sk-test", model="img-1", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(ImageProviderConfigError, match="403"):
        provider.generate("p")
    assert calls["n"] == 1


def test_exhausted_retries_raise_provider_error(monkeypatch):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        raise httpx.ConnectTimeout("boom", request=request)

    monkeypatch.setattr(imagegen_module.time, "sleep", lambda s: None)
    provider = ImageProvider(
        api_key="sk-test", model="img-1", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(ImageProviderError):
        provider.generate("p")
    assert calls["n"] == imagegen_module.IMAGE_ATTEMPTS


def test_missing_config_rejected():
    with pytest.raises(ImageProviderConfigError):
        ImageProvider(api_key="", model="m")
    with pytest.raises(ImageProviderConfigError):
        ImageProvider(api_key="k", model="")


def test_build_image_provider_variants():
    assert build_image_provider(Settings(imagegen_provider="none")) is None
    with pytest.raises(ImageProviderConfigError):
        build_image_provider(Settings(imagegen_provider="dream_machine"))
    provider = build_image_provider(
        Settings(imagegen_provider="openai_compatible", imagegen_api_key="k", imagegen_model="m")
    )
    assert provider.model == "m"
