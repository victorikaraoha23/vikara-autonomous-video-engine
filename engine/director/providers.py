"""Model-provider adapters for the AI director.

Adapters implement authentication, timeouts, bounded retries with backoff,
and rate-limit handling behind one interface. No vendor SDK is required:
the OpenAI-compatible adapter covers OpenAI, Mistral, OpenRouter, Groq,
and any other chat-completions API.
"""

from __future__ import annotations

import base64
import logging
import random
import time
from dataclasses import dataclass, field
from typing import Callable, Protocol, runtime_checkable

import httpx

from engine.config import Settings, get_settings

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}
PROVIDER_ATTEMPTS = 3
PROVIDER_BACKOFF_BASE = 1.0
PROVIDER_BACKOFF_CAP = 8.0


class ProviderError(Exception):
    """Retryable provider failure: timeout, transport error, 429 or 5xx."""


class ProviderConfigError(Exception):
    """Permanent provider failure: missing key, bad model, 4xx rejection."""


@dataclass
class ProviderResponse:
    text: str
    provider: str
    model: str
    usage: dict = field(default_factory=dict)


class TextProvider(Protocol):
    """Minimal interface the director needs from any model vendor."""

    name: str
    model: str

    def complete(self, system: str, prompt: str) -> ProviderResponse: ...


@runtime_checkable
class VisionProvider(Protocol):
    """Provider that can also review images (rendered frames, contact sheets)."""

    def complete_with_images(
        self, system: str, prompt: str, images: list[tuple[str, bytes]]
    ) -> ProviderResponse: ...


def _provider_backoff(attempt: int) -> float:
    attempt = max(1, attempt)
    delay = min(PROVIDER_BACKOFF_CAP, PROVIDER_BACKOFF_BASE * (2 ** (attempt - 1)))
    return delay * (0.5 + random.random() * 0.5)


class _HttpProvider:
    """Shared HTTP behaviour: bounded retries, backoff, status classification."""

    name = "http"

    def __init__(
        self,
        *,
        base_url: str,
        headers: dict[str, str],
        timeout_seconds: float,
        max_tokens: int,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._max_tokens = max_tokens
        self._client = httpx.Client(
            base_url=base_url,
            headers=headers,
            timeout=timeout_seconds,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def _post(
        self,
        path: str,
        payload: dict,
        extract_text: Callable[[dict], str],
    ) -> ProviderResponse:
        last_error: Exception | None = None
        for attempt in range(1, PROVIDER_ATTEMPTS + 1):
            try:
                response = self._client.post(path, json=payload)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = ProviderError(f"Provider request failed: {exc}")
            else:
                if response.status_code in RETRYABLE_STATUS:
                    last_error = ProviderError(
                        f"Provider returned HTTP {response.status_code}: "
                        f"{response.text[:200]}"
                    )
                elif response.status_code >= 400:
                    raise ProviderConfigError(
                        f"Provider rejected the request (HTTP {response.status_code}): "
                        f"{response.text[:200]}"
                    )
                else:
                    try:
                        data = response.json()
                    except ValueError as exc:
                        last_error = ProviderError(f"Provider returned invalid JSON: {exc}")
                    else:
                        usage = data.get("usage") if isinstance(data, dict) else None
                        return ProviderResponse(
                            text=extract_text(data),
                            provider=self.name,
                            model=self.model,
                            usage=usage if isinstance(usage, dict) else {},
                        )
            if attempt < PROVIDER_ATTEMPTS:
                time.sleep(_provider_backoff(attempt))
        raise last_error or ProviderError("Provider request failed")


class OpenAICompatibleProvider(_HttpProvider):
    """Chat-completions adapter for any OpenAI-compatible endpoint."""

    name = "openai_compatible"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 120.0,
        max_tokens: int = 4096,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise ProviderConfigError("An API key is required for openai_compatible providers")
        if not model:
            raise ProviderConfigError("A model name is required for openai_compatible providers")
        self.model = model
        super().__init__(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            timeout_seconds=timeout_seconds,
            max_tokens=max_tokens,
            transport=transport,
        )

    def complete(self, system: str, prompt: str) -> ProviderResponse:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": self._max_tokens,
        }
        return self._post("/chat/completions", payload, self._extract_text)

    def complete_with_images(
        self, system: str, prompt: str, images: list[tuple[str, bytes]]
    ) -> ProviderResponse:
        content: list[dict] = [{"type": "text", "text": prompt}]
        for name, data in images:
            encoded = base64.b64encode(data).decode("ascii")
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{encoded}", "detail": "low"},
                }
            )
            del name
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
            "max_tokens": self._max_tokens,
        }
        return self._post("/chat/completions", payload, self._extract_text)

    @staticmethod
    def _extract_text(data: dict) -> str:
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Malformed chat-completions response: {exc}") from exc
        if not isinstance(text, str) or not text.strip():
            raise ProviderError("Chat-completions response contained no text")
        return text


class AnthropicProvider(_HttpProvider):
    """Adapter for the Anthropic messages API."""

    name = "anthropic"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://api.anthropic.com",
        timeout_seconds: float = 120.0,
        max_tokens: int = 4096,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise ProviderConfigError("An API key is required for anthropic providers")
        if not model:
            raise ProviderConfigError("A model name is required for anthropic providers")
        self.model = model
        super().__init__(
            base_url=base_url,
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            timeout_seconds=timeout_seconds,
            max_tokens=max_tokens,
            transport=transport,
        )

    def complete(self, system: str, prompt: str) -> ProviderResponse:
        payload = {
            "model": self.model,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": self._max_tokens,
        }
        return self._post("/v1/messages", payload, self._extract_text)

    def complete_with_images(
        self, system: str, prompt: str, images: list[tuple[str, bytes]]
    ) -> ProviderResponse:
        content: list[dict] = []
        for name, data in images:
            encoded = base64.b64encode(data).decode("ascii")
            content.append(
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/jpeg", "data": encoded},
                }
            )
            del name
        content.append({"type": "text", "text": prompt})
        payload = {
            "model": self.model,
            "system": system,
            "messages": [{"role": "user", "content": content}],
            "max_tokens": self._max_tokens,
        }
        return self._post("/v1/messages", payload, self._extract_text)

    @staticmethod
    def _extract_text(data: dict) -> str:
        try:
            blocks = data["content"]
            text = "".join(
                block.get("text", "") for block in blocks if block.get("type") == "text"
            )
        except (KeyError, TypeError) as exc:
            raise ProviderError(f"Malformed messages response: {exc}") from exc
        if not text.strip():
            raise ProviderError("Messages response contained no text")
        return text


def build_provider(settings: Settings | None = None) -> TextProvider | None:
    """Build the configured director provider, or None when none is configured."""
    settings = settings or get_settings()
    provider = settings.director_provider
    if provider == "none":
        return None
    common = {
        "api_key": settings.director_api_key,
        "model": settings.director_model,
        "timeout_seconds": settings.director_timeout_seconds,
        "max_tokens": settings.director_max_output_tokens,
    }
    if provider == "openai_compatible":
        base_url = settings.director_base_url or "https://api.openai.com/v1"
        return OpenAICompatibleProvider(base_url=base_url, **common)
    if provider == "anthropic":
        base_url = settings.director_base_url or "https://api.anthropic.com"
        return AnthropicProvider(base_url=base_url, **common)
    raise ProviderConfigError(
        f"Unknown VIKARA_DIRECTOR_PROVIDER '{provider}'; "
        "expected 'none', 'openai_compatible', or 'anthropic'"
    )
