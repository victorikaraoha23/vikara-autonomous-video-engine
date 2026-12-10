from __future__ import annotations

import time

import pytest

from engine.delivery.signing import (
    create_download_token,
    signature_for,
    verify_download_token,
)

SECRET = "test-signing-secret"
JOB_ID = "job_abc123"


def test_create_and_verify_roundtrip():
    token, expires = create_download_token(JOB_ID, SECRET, ttl_seconds=300)
    assert expires > time.time()
    assert token.count(".") == 1
    assert verify_download_token(token, JOB_ID, SECRET) is True


def test_empty_secret_rejected_on_create():
    with pytest.raises(ValueError):
        create_download_token(JOB_ID, "", ttl_seconds=300)


def test_expired_token_rejected():
    token, _ = create_download_token(JOB_ID, SECRET, ttl_seconds=-1)
    assert verify_download_token(token, JOB_ID, SECRET) is False


def test_token_bound_to_job():
    token, _ = create_download_token(JOB_ID, SECRET, ttl_seconds=300)
    assert verify_download_token(token, "job_other", SECRET) is False


def test_tampered_token_rejected():
    token, _ = create_download_token(JOB_ID, SECRET, ttl_seconds=300)
    expires, _, signature = token.partition(".")
    tampered = f"{expires}.{'0' * len(signature)}"
    assert verify_download_token(tampered, JOB_ID, SECRET) is False
    assert verify_download_token(f"{expires}.{signature}x", JOB_ID, SECRET) is False


def test_malformed_tokens_rejected():
    for bad in ("", "not-a-token", ".abc", "12345.", "x.y"):
        assert verify_download_token(bad, JOB_ID, SECRET) is False


def test_wrong_secret_rejected():
    token, _ = create_download_token(JOB_ID, SECRET, ttl_seconds=300)
    assert verify_download_token(token, JOB_ID, "other-secret") is False


def test_signature_for_matches_hmac():
    body = b'{"job_id": "job_abc123", "status": "completed"}'
    signature = signature_for(body, SECRET)
    assert signature.startswith("sha256=")
    assert len(signature) == len("sha256=") + 64
    assert signature == signature_for(body, SECRET)
    assert signature != signature_for(body + b"x", SECRET)
    assert signature != signature_for(body, "other-secret")
