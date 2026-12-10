from __future__ import annotations

import json
import socket
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from engine.delivery.signing import signature_for
from engine.delivery.webhooks import (
    BACKOFF_CAP_SECONDS,
    WebhookDispatcher,
    deliver_webhook,
    schedule_callback,
    validate_callback_url,
)
from engine.database.repositories import WebhookDeliveryRepository
from engine.database.session import create_all, get_engine, session_scope
from tests.conftest import reset_database

SECRET = "hook-secret"
CALLBACK_URL = "https://n8n.example.com/webhook/vikara"
PAYLOAD = {"job_id": "job_x1", "status": "completed", "title": "t"}


# --- URL validation (SSRF) ---


@pytest.mark.parametrize(
    "url",
    [
        "https://n8n.example.com/webhook",
        "http://n8n.example.com:5678/webhook",
    ],
)
def test_valid_public_urls_accepted(url):
    validate_callback_url(url, allow_private_networks=True)


@pytest.mark.parametrize(
    "url",
    ["ftp://n8n.example.com", "file:///etc/passwd", "https:///no-host", ""],
)
def test_invalid_scheme_or_host_rejected(url):
    with pytest.raises(ValueError):
        validate_callback_url(url, allow_private_networks=True)


def test_private_addresses_rejected_when_disallowed():
    for url in (
        "http://127.0.0.1:5678/webhook",
        "http://10.0.0.5/webhook",
        "http://169.254.169.254/latest/meta-data",
    ):
        with pytest.raises(ValueError, match="non-public"):
            validate_callback_url(url, allow_private_networks=False)


def test_private_addresses_allowed_by_default():
    validate_callback_url("http://127.0.0.1:5678/webhook")


def test_unresolvable_host_rejected_when_disallowed(monkeypatch):
    def fake_getaddrinfo(host, port):
        raise socket.gaierror(8, "Name or service not known")

    monkeypatch.setattr("engine.delivery.webhooks.socket.getaddrinfo", fake_getaddrinfo)
    with pytest.raises(ValueError, match="does not resolve"):
        validate_callback_url("https://n8n.example.com/webhook", allow_private_networks=False)


# --- deliver_webhook ---


def test_deliver_webhook_sends_signed_body():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = request.content
        seen["signature"] = request.headers.get("X-Vikara-Signature")
        return httpx.Response(200)

    result = deliver_webhook(
        CALLBACK_URL, PAYLOAD, secret=SECRET, transport=httpx.MockTransport(handler)
    )
    assert result.ok is True
    assert result.status_code == 200
    assert seen["url"] == CALLBACK_URL
    assert json.loads(seen["body"]) == PAYLOAD
    assert seen["signature"] == signature_for(seen["body"], SECRET)


def test_deliver_webhook_without_secret_has_no_signature_header():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["signature"] = request.headers.get("X-Vikara-Signature")
        return httpx.Response(200)

    deliver_webhook(CALLBACK_URL, PAYLOAD, transport=httpx.MockTransport(handler))
    assert seen["signature"] is None


@pytest.mark.parametrize("status_code", [301, 400, 500])
def test_deliver_webhook_non_2xx_fails(status_code):
    result = deliver_webhook(
        CALLBACK_URL,
        PAYLOAD,
        transport=httpx.MockTransport(lambda request: httpx.Response(status_code)),
    )
    assert result.ok is False
    assert result.status_code == status_code


def test_deliver_webhook_connection_error_is_caught():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom")

    result = deliver_webhook(
        CALLBACK_URL, PAYLOAD, transport=httpx.MockTransport(handler)
    )
    assert result.ok is False
    assert result.status_code is None
    assert "boom" in (result.error or "")


# --- schedule_callback + dispatcher against the real database ---


@pytest.fixture()
def repo() -> WebhookDeliveryRepository:
    reset_database()
    create_all(get_engine())
    return WebhookDeliveryRepository()


def test_schedule_callback_persists_delivery(repo: WebhookDeliveryRepository):
    delivery_id = schedule_callback(repo, "job_x1", CALLBACK_URL, PAYLOAD)
    assert delivery_id is not None
    delivery = repo.get(delivery_id)
    assert delivery is not None
    assert delivery.status == "pending"
    assert delivery.attempts == 0
    assert delivery.payload == PAYLOAD


def test_schedule_callback_rejects_unsafe_url(repo: WebhookDeliveryRepository):
    assert schedule_callback(repo, "job_x1", "ftp://bad", PAYLOAD) is None
    assert repo.list_for_job("job_x1") == []


def test_schedule_callback_enforces_private_network_policy(repo: WebhookDeliveryRepository):
    assert (
        schedule_callback(
            repo,
            "job_x1",
            "http://127.0.0.1:5678/hook",
            PAYLOAD,
            allow_private_networks=False,
        )
        is None
    )


def test_dispatcher_delivers_and_marks_delivered(repo: WebhookDeliveryRepository):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["signature"] = request.headers.get("X-Vikara-Signature")
        seen["body"] = request.content
        return httpx.Response(200)

    schedule_callback(repo, "job_x1", CALLBACK_URL, PAYLOAD)
    dispatcher = WebhookDispatcher(
        repo, secret=SECRET, transport=httpx.MockTransport(handler)
    )
    assert dispatcher.run_once() == 1
    deliveries = repo.list_for_job("job_x1")
    assert len(deliveries) == 1
    assert deliveries[0].status == "delivered"
    assert deliveries[0].last_status_code == 200
    assert seen["signature"] == signature_for(seen["body"], SECRET)
    assert dispatcher.run_once() == 0


def test_dispatcher_retries_with_backoff(repo: WebhookDeliveryRepository):
    schedule_callback(repo, "job_x1", CALLBACK_URL, PAYLOAD)
    dispatcher = WebhookDispatcher(
        repo,
        secret=SECRET,
        max_attempts=2,
        transport=httpx.MockTransport(lambda request: httpx.Response(500)),
    )
    assert dispatcher.run_once() == 1
    delivery = repo.list_for_job("job_x1")[0]
    assert delivery.status == "pending"
    assert delivery.attempts == 1
    assert delivery.last_status_code == 500
    assert delivery.next_attempt_at is not None
    assert delivery.next_attempt_at > datetime.utcnow()
    max_wait = delivery.next_attempt_at - datetime.utcnow()
    assert max_wait <= timedelta(seconds=BACKOFF_CAP_SECONDS)


def test_dispatcher_marks_exhausted_after_max_attempts(repo: WebhookDeliveryRepository):
    schedule_callback(repo, "job_x1", CALLBACK_URL, PAYLOAD, max_attempts=2)
    dispatcher = WebhookDispatcher(
        repo,
        secret=SECRET,
        max_attempts=2,
        transport=httpx.MockTransport(lambda request: httpx.Response(503)),
    )
    assert dispatcher.run_once() == 1
    delivery = repo.list_for_job("job_x1")[0]
    assert delivery.status == "pending"

    with session_scope() as session:
        row = session.get(type(delivery), delivery.id)
        assert row is not None
        row.next_attempt_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        session.add(row)

    assert dispatcher.run_once() == 1
    delivery = repo.list_for_job("job_x1")[0]
    assert delivery.status == "failed"
    assert delivery.attempts == 2
    assert delivery.delivered_at is None
    assert dispatcher.run_once() == 0
