"""Webhook callbacks: notify n8n when a job reaches a terminal state.

Callbacks are decoupled from rendering: the worker only *schedules* a
delivery (persisted, retried independently with bounded attempts and
backoff), and a dispatcher process sends it. The request body is signed with
the shared HMAC secret so n8n can authenticate it. Callback URLs are
validated against SSRF (scheme + resolved IP ranges).
"""

from __future__ import annotations

import ipaddress
import json
import logging
import random
import socket
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from engine.delivery.signing import signature_for

logger = logging.getLogger(__name__)

BACKOFF_CAP_SECONDS = 60.0


def validate_callback_url(url: str, *, allow_private_networks: bool = True) -> None:
    """Raise ValueError unless the URL is a safe http(s) callback target."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Callback URL must use http or https")
    if not parsed.hostname:
        raise ValueError("Callback URL has no hostname")
    if allow_private_networks:
        return
    try:
        infos = socket.getaddrinfo(parsed.hostname, parsed.port or None)
    except socket.gaierror as exc:
        raise ValueError(f"Callback host does not resolve: {exc}") from exc
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_reserved
            or address.is_multicast
        ):
            raise ValueError(
                f"Callback host resolves to a non-public address ({address})"
            )


@dataclass
class DeliveryResult:
    ok: bool
    status_code: int | None
    error: str | None


def deliver_webhook(
    url: str,
    payload: dict,
    *,
    secret: str = "",
    timeout_seconds: float = 10.0,
    transport: httpx.BaseTransport | None = None,
) -> DeliveryResult:
    """POST one signed callback. 2xx counts as delivered."""
    body = json.dumps(payload, sort_keys=True).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if secret:
        headers["X-Vikara-Signature"] = signature_for(body, secret)
    try:
        with httpx.Client(timeout=timeout_seconds, transport=transport) as client:
            response = client.post(url, content=body, headers=headers)
    except (httpx.HTTPError, OSError) as exc:
        return DeliveryResult(False, None, str(exc)[:500])
    if 200 <= response.status_code < 300:
        return DeliveryResult(True, response.status_code, None)
    return DeliveryResult(False, response.status_code, f"HTTP {response.status_code}")


def schedule_callback(
    repo,
    job_id: str,
    url: str,
    payload: dict,
    *,
    max_attempts: int = 5,
    allow_private_networks: bool = True,
) -> str | None:
    """Persist a callback delivery; returns the delivery id (or None if skipped)."""
    try:
        validate_callback_url(
            url, allow_private_networks=allow_private_networks
        )
    except ValueError as exc:
        logger.warning(
            "Callback URL rejected",
            extra={"extra": {"job_id": job_id, "error": str(exc)}},
        )
        return None
    delivery = repo.create(
        job_id=job_id,
        url=url,
        payload=payload,
        max_attempts=max_attempts,
    )
    logger.info(
        "Callback scheduled",
        extra={"extra": {"job_id": job_id, "delivery_id": delivery.id}},
    )
    return delivery.id


class WebhookDispatcher:
    """Background loop that sends due callback deliveries with bounded retries."""

    def __init__(
        self,
        repo,
        *,
        secret: str = "",
        timeout_seconds: float = 10.0,
        max_attempts: int = 5,
        poll_interval_seconds: float = 5.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.repo = repo
        self.secret = secret
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max_attempts
        self.poll_interval_seconds = poll_interval_seconds
        self.transport = transport
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        while not self._stop.is_set():
            self.run_once()
            self._stop.wait(self.poll_interval_seconds)

    def run_once(self) -> int:
        """Process due deliveries once; returns the number attempted."""
        attempted = 0
        for delivery in self.repo.get_due(limit=20):
            if not self.repo.claim(delivery.id):
                continue
            result = deliver_webhook(
                delivery.url,
                delivery.payload,
                secret=self.secret,
                timeout_seconds=self.timeout_seconds,
                transport=self.transport,
            )
            attempted += 1
            if result.ok:
                self.repo.mark_delivered(delivery.id, result.status_code)
                continue
            attempts = delivery.attempts + 1
            if attempts >= self.max_attempts:
                self.repo.mark_failed(
                    delivery.id, attempts, result.error, result.status_code,
                    exhausted=True,
                )
                logger.error(
                    "Callback delivery exhausted",
                    extra={"extra": {"delivery_id": delivery.id, "error": result.error}},
                )
            else:
                delay = min(BACKOFF_CAP_SECONDS, 2.0 ** attempts) + random.random()
                self.repo.mark_failed(
                    delivery.id, attempts, result.error, result.status_code,
                    retry_at=time.time() + delay,
                )
                logger.warning(
                    "Callback delivery failed; will retry",
                    extra={
                        "extra": {
                            "delivery_id": delivery.id,
                            "attempt": attempts,
                            "error": result.error,
                        }
                    },
                )
        return attempted
