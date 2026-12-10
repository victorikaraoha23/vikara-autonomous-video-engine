from __future__ import annotations

import json
import socket
from urllib.parse import urlparse
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from engine.database.repositories import WebhookDeliveryRepository
from engine.database.session import create_all, get_engine, session_scope
from engine.delivery.signing import signature_for
from engine.delivery.webhooks import (
    WebhookDispatcher,
    deliver_webhook,
    schedule_callback,
    validate_callback_url,
)
from tests.conftest import reset_database

SECRET = "hook-secret"
CALLBACK_URL = "https://n8n.example.com/webhook/vikara"
PAYLOAD = {"job_id": "job_x1", "status": "completed", "title": "t"}


def test_public_url_accepted_with_explicit_local_test_bypass():
    validate_callback_url(CALLBACK_URL, allow_private_networks=True, allowed_hosts={"n8n.example.com"})


@pytest.mark.parametrize("url", ["ftp://n8n.example.com", "file:///etc/passwd", "https:///no-host", ""])
def test_invalid_scheme_or_host_rejected(url):
    with pytest.raises(ValueError):
        validate_callback_url(url, allow_private_networks=True, allowed_hosts={"n8n.example.com"})


def test_private_addresses_rejected_by_default():
    for url in (
        "http://127.0.0.1:5678/webhook",
        "http://10.0.0.5/webhook",
        "http://169.254.169.254/latest/meta-data",
    ):
        with pytest.raises(ValueError, match="non-public"):
            validate_callback_url(url, allowed_hosts={urlparse(url).hostname})


def test_private_addresses_allowed_only_when_explicitly_enabled():
    validate_callback_url("http://127.0.0.1:5678/webhook", allow_private_networks=True, allowed_hosts={"127.0.0.1"})


def test_callback_host_allowlist_is_exact():
    validate_callback_url(
        CALLBACK_URL,
        allow_private_networks=True,
        allowed_hosts={"n8n.example.com"},
    )
    with pytest.raises(ValueError, match="not in VIKARA_WEBHOOK_ALLOWED_HOSTS"):
        validate_callback_url(
            "https://evil.example.com/hook",
            allow_private_networks=True,
            allowed_hosts={"n8n.example.com"},
        )


def test_callback_url_rejects_embedded_credentials():
    with pytest.raises(ValueError, match="embedded credentials"):
        validate_callback_url("https://user:pass@n8n.example.com/hook", allow_private_networks=True, allowed_hosts={"n8n.example.com"})


def test_unresolvable_host_rejected_when_disallowed(monkeypatch):
    def fake_getaddrinfo(host, port):
        raise socket.gaierror(8, "Name or service not known")

    monkeypatch.setattr("engine.delivery.webhooks.socket.getaddrinfo", fake_getaddrinfo)
    with pytest.raises(ValueError, match="does not resolve"):
        validate_callback_url(CALLBACK_URL, allowed_hosts={"n8n.example.com"})


def test_deliver_webhook_sends_signed_body_and_ignores_environment_proxy():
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


@pytest.fixture()
def repo() -> WebhookDeliveryRepository:
    reset_database()
    create_all(get_engine())
    return WebhookDeliveryRepository()


def test_schedule_callback_persists_delivery(repo: WebhookDeliveryRepository):
    delivery_id = schedule_callback(
        repo, "job_x1", CALLBACK_URL, PAYLOAD, allow_private_networks=True, allowed_hosts={"n8n.example.com"}
    )
    assert delivery_id is not None
    delivery = repo.get(delivery_id)
    assert delivery is not None
    assert delivery.status == "pending"
    assert delivery.attempts == 0
    assert delivery.payload == PAYLOAD


def test_schedule_callback_rejects_unsafe_url(repo: WebhookDeliveryRepository):
    assert schedule_callback(repo, "job_x1", "ftp://bad", PAYLOAD) is None
    assert repo.list_for_job("job_x1") == []


def test_schedule_callback_rejects_private_destination_by_default(repo: WebhookDeliveryRepository):
    assert schedule_callback(repo, "job_x1", "http://127.0.0.1:5678/hook", PAYLOAD, allowed_hosts={"127.0.0.1"}) is None


def test_webhook_claim_has_single_winner(repo: WebhookDeliveryRepository):
    delivery_id = schedule_callback(
        repo, "job_claim", CALLBACK_URL, PAYLOAD, allow_private_networks=True, allowed_hosts={"n8n.example.com"}
    )
    assert delivery_id is not None
    assert repo.claim(delivery_id) is True
    assert repo.claim(delivery_id) is False


def test_dispatcher_delivers_and_marks_delivered(repo: WebhookDeliveryRepository):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["signature"] = request.headers.get("X-Vikara-Signature")
        seen["body"] = request.content
        return httpx.Response(200)

    schedule_callback(repo, "job_x1", CALLBACK_URL, PAYLOAD, allow_private_networks=True, allowed_hosts={"n8n.example.com"})
    dispatcher = WebhookDispatcher(
        repo,
        secret=SECRET,
        transport=httpx.MockTransport(handler),
        allow_private_networks=True,
        allowed_hosts={"n8n.example.com"},
    )
    assert dispatcher.run_once() == 1
    deliveries = repo.list_for_job("job_x1")
    assert len(deliveries) == 1
    assert deliveries[0].status == "delivered"
    assert deliveries[0].last_status_code == 200
    assert seen["signature"] == signature_for(seen["body"], SECRET)
    assert dispatcher.run_once() == 0


def test_dispatcher_retries_with_bounded_backoff(repo: WebhookDeliveryRepository):
    delivery_id = schedule_callback(
        repo, "job_retry", CALLBACK_URL, PAYLOAD,
        max_attempts=2, allow_private_networks=True, allowed_hosts={"n8n.example.com"},
    )
    assert delivery_id is not None
    dispatcher = WebhookDispatcher(
        repo,
        secret=SECRET,
        transport=httpx.MockTransport(lambda request: httpx.Response(500)),
        allow_private_networks=True,
        allowed_hosts={"n8n.example.com"},
    )
    assert dispatcher.run_once() == 1
    delivery = repo.get(delivery_id)
    assert delivery.status == "pending"
    assert delivery.attempts == 1
    assert delivery.next_attempt_at is not None
    with session_scope() as session:
        row = session.get(type(delivery), delivery_id)
        row.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        session.add(row)
    assert dispatcher.run_once() == 1
    delivery = repo.get(delivery_id)
    assert delivery.status == "failed"
    assert delivery.attempts == 2


def test_dispatcher_recovers_abandoned_sending_delivery(repo: WebhookDeliveryRepository):
    delivery_id = schedule_callback(
        repo, "job_recover", CALLBACK_URL, PAYLOAD, allow_private_networks=True, allowed_hosts={"n8n.example.com"}
    )
    assert delivery_id is not None
    assert repo.claim(delivery_id) is True
    with session_scope() as session:
        row = session.get(type(repo.get(delivery_id)), delivery_id)
        row.updated_at = datetime.now(UTC) - timedelta(minutes=5)
        session.add(row)
    dispatcher = WebhookDispatcher(
        repo,
        transport=httpx.MockTransport(lambda request: httpx.Response(200)),
        allow_private_networks=True,
        allowed_hosts={"n8n.example.com"},
    )
    assert dispatcher.run_once() == 1
    assert repo.get(delivery_id).status == "delivered"


def test_abandoned_webhook_claims_consume_retry_budget(repo: WebhookDeliveryRepository):
    delivery_id = schedule_callback(
        repo, "job_abandoned", CALLBACK_URL, PAYLOAD,
        max_attempts=1, allow_private_networks=True, allowed_hosts={"n8n.example.com"},
    )
    assert delivery_id is not None
    assert repo.claim(delivery_id) is True
    with session_scope() as session:
        row = session.get(type(repo.get(delivery_id)), delivery_id)
        row.updated_at = datetime.now(UTC) - timedelta(minutes=5)
        session.add(row)
    assert repo.recover_stale_sending(stale_after_seconds=30) == 1
    delivery = repo.get(delivery_id)
    assert delivery.status == "failed"
    assert delivery.attempts == 1
