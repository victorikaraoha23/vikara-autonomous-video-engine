"""Narration (TTS) provider adapter: vendor integration behind one interface.

Mirrors the image-generation adapter: plain HTTP against an OpenAI-compatible
`POST {base_url}/audio/speech` endpoint, bounded retries, and a strict split
between retryable failures and permanent capability errors.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Protocol

import httpx

from engine.config import get_settings

logger = logging.getLogger(__name__)

TTS_ATTEMPTS = 3
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class NarrationProviderConfigError(Exception):
    """The narration provider is misconfigured (permanent)."""


class NarrationProviderError(Exception):
    """Transient narration provider failure (retryable)."""


@dataclass(frozen=True)
class NarrationResult:
    data: bytes
    content_type: str
    model: str
    voice: str


class NarrationProvider(Protocol):
    name: str

    def speak(self, text: str, *, voice: str, speed: float) -> NarrationResult: ...


class OpenAICompatibleNarration:
    """Text-to-speech via any OpenAI-compatible /audio/speech endpoint."""

    name = "openai_compatible"

    def __init__(
        self,
        base_url: str,
        api_key: str | None,
        model: str,
        timeout_seconds: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not base_url:
            raise NarrationProviderConfigError("Narration provider requires a base URL")
        if not model:
            raise NarrationProviderConfigError("Narration provider requires a model")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    def speak(self, text: str, *, voice: str, speed: float) -> NarrationResult:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "voice": voice,
            "input": text[:4096],
            "response_format": "mp3",
            "speed": speed,
        }
        last_error: Exception | None = None
        for attempt in range(1, TTS_ATTEMPTS + 1):
            try:
                with httpx.Client(
                    timeout=self.timeout_seconds, transport=self.transport
                ) as client:
                    response = client.post(
                        f"{self.base_url}/audio/speech",
                        headers=headers,
                        json=payload,
                    )
                if response.status_code in RETRYABLE_STATUS:
                    last_error = NarrationProviderError(
                        f"Narration provider returned {response.status_code}"
                    )
                elif response.status_code >= 400:
                    raise NarrationProviderConfigError(
                        f"Narration provider rejected the request "
                        f"({response.status_code}): {response.text[:200]}"
                    )
                elif not response.content:
                    last_error = NarrationProviderError(
                        "Narration provider returned an empty audio payload"
                    )
                else:
                    return NarrationResult(
                        data=response.content,
                        content_type=response.headers.get(
                            "content-type", "audio/mpeg"
                        ),
                        model=self.model,
                        voice=voice,
                    )
            except NarrationProviderConfigError:
                raise
            except (httpx.HTTPError, OSError) as exc:
                last_error = NarrationProviderError(f"Narration request failed: {exc}")
            if attempt < TTS_ATTEMPTS:
                delay = min(4.0, 2 ** attempt + 0.5)
                logger.warning(
                    "Narration provider attempt failed; retrying",
                    extra={"extra": {"attempt": attempt, "error": str(last_error)[:200]}},
                )
                time.sleep(delay)
        raise last_error or NarrationProviderError("Narration provider failed")


EDGE_DEFAULT_VOICE = "en-US-AndrewMultilingualNeural"


def normalise_edge_voice(voice: str | None) -> str:
    """Map non-edge voice names (e.g. the OpenAI default "alloy") to a real edge voice."""
    if voice and "Neural" in voice:
        return voice
    return EDGE_DEFAULT_VOICE


def edge_rate(speed: float) -> str:
    """Convert a playback multiplier (1.0 = normal) into edge-tts rate syntax."""
    return f"{int(round((speed - 1) * 100)):+d}%"


def _edge_synthesize(text: str, voice: str, rate: str) -> bytes:
    """Blocking synthesis helper (module-level so tests can monkeypatch it)."""
    import asyncio

    import edge_tts

    async def _collect() -> bytes:
        chunks: list[bytes] = []
        stream = edge_tts.Communicate(text, voice, rate=rate).stream()
        async for chunk in stream:
            if chunk["type"] == "audio":
                chunks.append(chunk["data"])
        return b"".join(chunks)

    return asyncio.run(_collect())


class EdgeNarration:
    """Free neural TTS via the Microsoft Edge read-aloud service (edge-tts)."""

    name = "edge"

    def __init__(self, voice: str, speed: float, timeout_seconds: float) -> None:
        self.default_voice = normalise_edge_voice(voice)
        if self.default_voice != voice:
            logger.warning(
                "Configured narration voice is not an edge voice; using default",
                extra={"extra": {"configured": voice, "resolved": self.default_voice}},
            )
        self.default_speed = speed
        self.timeout_seconds = timeout_seconds

    def speak(self, text: str, *, voice: str, speed: float) -> NarrationResult:
        resolved_voice = normalise_edge_voice(voice or self.default_voice)
        rate = edge_rate(speed if speed and speed > 0 else self.default_speed)
        last_error: Exception | None = None
        for attempt in range(1, TTS_ATTEMPTS + 1):
            try:
                data = _edge_synthesize(text[:4096], resolved_voice, rate)
                if not data:
                    last_error = NarrationProviderError(
                        "Edge narration returned an empty audio payload"
                    )
                else:
                    return NarrationResult(
                        data=data,
                        content_type="audio/mpeg",
                        model="edge-tts",
                        voice=resolved_voice,
                    )
            except ValueError as exc:
                raise NarrationProviderConfigError(
                    f"Edge narration rejected voice {resolved_voice!r}: {exc}"
                ) from exc
            except (OSError, RuntimeError) as exc:
                last_error = NarrationProviderError(f"Edge narration failed: {exc}")
            if attempt < TTS_ATTEMPTS:
                delay = min(4.0, 2 ** attempt + 0.5)
                logger.warning(
                    "Edge narration attempt failed; retrying",
                    extra={"extra": {"attempt": attempt, "error": str(last_error)[:200]}},
                )
                time.sleep(delay)
        raise last_error or NarrationProviderError("Edge narration failed")


def build_narration_provider(settings=None) -> NarrationProvider | None:
    settings = settings or get_settings()
    if settings.narration_provider == "none":
        return None
    if settings.narration_provider == "openai_compatible":
        return OpenAICompatibleNarration(
            base_url=settings.narration_base_url,
            api_key=settings.narration_api_key,
            model=settings.narration_model,
            timeout_seconds=settings.narration_timeout_seconds,
        )
    if settings.narration_provider == "edge":
        return EdgeNarration(
            voice=settings.narration_voice,
            speed=settings.narration_speed,
            timeout_seconds=settings.narration_timeout_seconds,
        )
    raise NarrationProviderConfigError(
        f"Unknown narration provider: {settings.narration_provider}"
    )
