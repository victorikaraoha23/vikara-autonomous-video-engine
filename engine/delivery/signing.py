"""HMAC signing: short-lived download URLs and webhook request signatures.

Tokens are `<expiry>.<hex hmac>` bound to one job ID. No secrets or job state
are embedded in the token itself; the signature is verified server-side with
constant-time comparison.
"""

from __future__ import annotations

import hashlib
import hmac
import time


def _mac(secret: str, message: str) -> str:
    return hmac.new(
        secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def create_download_token(job_id: str, secret: str, ttl_seconds: int) -> tuple[str, int]:
    """Return (token, expires_at_epoch) granting download access to one job."""
    if not secret:
        raise ValueError("Signing secret is not configured")
    expires = int(time.time()) + ttl_seconds
    token = f"{expires}.{_mac(secret, f'{job_id}:{expires}')}"
    return token, expires


def verify_download_token(token: str, job_id: str, secret: str) -> bool:
    """Check a download token: well-formed, unexpired, and bound to this job."""
    if not secret or not token or "." not in token:
        return False
    expires_raw, _, signature = token.partition(".")
    if not expires_raw.isdigit() or not signature:
        return False
    expires = int(expires_raw)
    if expires < time.time():
        return False
    return hmac.compare_digest(signature, _mac(secret, f"{job_id}:{expires}"))


def signature_for(body: bytes, secret: str) -> str:
    """HMAC-SHA256 signature for a webhook request body (`sha256=<hex>`)."""
    return f"sha256={_mac(secret, body.decode('utf-8', errors='replace'))}"
