"""Image-generation adapter: generated 2D imagery behind a provider interface.

Same adapter discipline as the director: no vendor SDK, configurable base URL
(OpenAI-compatible images API covers OpenAI, Mistral-style gateways, and
self-hosted generators), bounded retries, and cost/usage metadata.
"""

from __future__ import annotations

import base64
import logging
import time
from dataclasses import dataclass

import httpx

from engine.config import Settings, get_settings

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}
IMAGE_ATTEMPTS = 3


class ImageProviderError(Exception):
    """Retryable image-generation failure."""


class ImageProviderConfigError(Exception):
    """Permanent image-generation failure (missing key, bad request)."""


@dataclass
class GeneratedImage:
    data: bytes
    provider: str
    model: str


class ImageProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 120.0,
        size: str = "1024x1024",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise ImageProviderConfigError("An API key is required for image generation")
        if not model:
            raise ImageProviderConfigError("A model name is required for image generation")
        self.model = model
        self.size = size
        self._client = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            timeout=timeout_seconds,
            transport=transport,
        )

    def generate(self, prompt: str) -> GeneratedImage:
        payload = {
            "model": self.model,
            "prompt": prompt,
            "n": 1,
            "size": self.size,
            "response_format": "b64_json",
        }
        last_error: Exception | None = None
        for attempt in range(1, IMAGE_ATTEMPTS + 1):
            try:
                response = self._client.post("/images/generations", json=payload)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = ImageProviderError(f"Image provider request failed: {exc}")
            else:
                if response.status_code in RETRYABLE_STATUS:
                    last_error = ImageProviderError(
                        f"Image provider returned HTTP {response.status_code}"
                    )
                elif response.status_code >= 400:
                    raise ImageProviderConfigError(
                        f"Image provider rejected the request "
                        f"(HTTP {response.status_code}): {response.text[:200]}"
                    )
                else:
                    try:
                        data = response.json()
                        b64 = data["data"][0]["b64_json"]
                    except (KeyError, IndexError, TypeError, ValueError) as exc:
                        last_error = ImageProviderError(
                            f"Malformed image response: {exc}"
                        )
                    else:
                        return GeneratedImage(
                            data=base64.b64decode(b64),
                            provider="openai_compatible",
                            model=self.model,
                        )
            if attempt < IMAGE_ATTEMPTS:
                time.sleep(min(8.0, 2.0 * attempt) * (0.5 + (attempt % 2) * 0.5))
        raise last_error or ImageProviderError("Image generation failed")


def build_image_provider(settings: Settings | None = None) -> ImageProvider | None:
    settings = settings or get_settings()
    if settings.imagegen_provider == "none":
        return None
    if settings.imagegen_provider != "openai_compatible":
        raise ImageProviderConfigError(
            f"Unknown VIKARA_IMAGEGEN_PROVIDER '{settings.imagegen_provider}'; "
            "expected 'none' or 'openai_compatible'"
        )
    return ImageProvider(
        api_key=settings.imagegen_api_key,
        model=settings.imagegen_model,
        base_url=settings.imagegen_base_url or "https://api.openai.com/v1",
        timeout_seconds=settings.imagegen_timeout_seconds,
    )
