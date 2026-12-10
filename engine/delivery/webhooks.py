"""Durable, SSRF-resistant webhook delivery for terminal job events."""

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
BACKOFF_CAP_SECONDS = 300.0


def validate_callback_url(
    url: str,
    *,
    allow_private_networks: bool = False,
    allowed_hosts: set[str] | None = None,
) -> None:
    """Reject unsafe callback targets before persisting and immediately before sending."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Callback URL must use http or https")
    if not parsed.hostname:
        raise ValueError("Callback URL has no hostname")
    if parsed.username or parsed.password:
        raise ValueError("Callback URL must not contain embedded credentials")
    host = parsed.hostname.rstrip(".").lower()
    normalized_hosts = {item.rstrip(".").lower() for item in (allowed_hosts or set())}
    if not normalized_hosts:
        raise ValueError("VIKARA_WEBHOOK_ALLOWED_HOSTS must contain at least one hostname")
    if host not in normalized_hosts:
        raise ValueError("Callback host is not in VIKARA_WEBHOOK_ALLOWED_HOSTS")
    if allow_private_networks:
        return
    try:
        port = parsed.port
        infos = socket.getaddrinfo(host, port or None)
    except (socket.gaierror, ValueError) as exc:
        raise ValueError(f"Callback host does not resolve safely: {exc}") from exc
    if not infos:
        raise ValueError("Callback host has no resolved addresses")
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not address.is_global:
            raise ValueError(f"Callback host resolves to a non-public address ({address})")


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
    """POST one signed callback. Redirects and environment proxies are disabled."""
    body = json.dumps(payload, sort_keys=True).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if secret:
        headers["X-Vikara-Signature"] = signature_for(body, secret)
    try:
        with httpx.Client(
            timeout=timeout_seconds,
            transport=transport,
            follow_redirects=False,
            trust_env=False,
        ) as client:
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
    allow_private_networks: bool = False,
    allowed_hosts: set[str] | None = None,
) -> str | None:
    """Persist a callback after validating its destination."""
    try:
        validate_callback_url(
            url,
            allow_private_networks=allow_private_networks,
            allowed_hosts=allowed_hosts,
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
    """Background loop that sends durable callback deliveries with bounded retries."""

    def __init__(
        self,
        repo,
        *,
        secret: str = "",
        timeout_seconds: float = 10.0,
        max_attempts: int = 5,
        poll_interval_seconds: float = 5.0,
        transport: httpx.BaseTransport | None = None,
        allow_private_networks: bool = False,
        allowed_hosts: set[str] | None = None,
        public_base_url: str = "",
        signed_url_ttl_seconds: int = 300,
    ) -> None:
        self.repo = repo
        self.secret = secret
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max_attempts
        self.poll_interval_seconds = poll_interval_seconds
        self.transport = transport
        self.allow_private_networks = allow_private_networks
        self.allowed_hosts = allowed_hosts
        self.public_base_url = public_base_url.rstrip("/")
        self.signed_url_ttl_seconds = signed_url_ttl_seconds
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        while not self._stop.is_set():
            try:
                self.run_once()
            except Exception:
                logger.exception("Webhook dispatcher iteration failed")
            self._stop.wait(self.poll_interval_seconds)

    def run_once(self) -> int:
        """Process due deliveries once; returns the number attempted."""
        attempted = 0
        self.repo.recover_stale_sending(
            stale_after_seconds=max(30, int(self.timeout_seconds * 3))
        )
        for delivery in self.repo.get_due(limit=20):
            if not self.repo.claim(delivery.id):
                continue
            payload = dict(delivery.payload or {})
            if payload.get("status") == "completed" and self.secret and self.public_base_url:
                from engine.delivery.signing import create_download_token

                token, _ = create_download_token(
                    delivery.job_id, self.secret, self.signed_url_ttl_seconds
                )
                query = f"?token={token}"
                payload["video_url"] = (
                    f"{self.public_base_url}/v1/jobs/{delivery.job_id}/video{query}"
                )
                payload["result_url"] = (
                    f"{self.public_base_url}/v1/jobs/{delivery.job_id}/result{query}"
                )
            try:
                validate_callback_url(
                    delivery.url,
                    allow_private_networks=self.allow_private_networks,
                    allowed_hosts=self.allowed_hosts,
                )
                result = deliver_webhook(
                    delivery.url,
                    payload,
                    secret=self.secret,
                    timeout_seconds=self.timeout_seconds,
                    transport=self.transport,
                )
            except ValueError as exc:
                result = DeliveryResult(False, None, str(exc)[:500])
            attempted += 1
            if result.ok:
                self.repo.mark_delivered(delivery.id, result.status_code)
                continue
            attempts = delivery.attempts + 1
            max_attempts = delivery.max_attempts or self.max_attempts
            if attempts >= max_attempts:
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
