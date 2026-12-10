from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, Query, status

from api.app.core.config import get_settings


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    expected = get_settings().api_key
    if expected is None:
        return
    if x_api_key is None or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing API key"
        )


def verify_download_access(
    job_id: str,
    token: str | None = Query(default=None),
    x_api_key: str | None = Header(default=None),
) -> None:
    """Download endpoints accept either the API key or a signed job token."""
    from engine.delivery.signing import verify_download_token

    settings = get_settings()
    if settings.api_key is None:
        return
    if token and settings.signing_secret:
        if verify_download_token(token, job_id, settings.signing_secret):
            return
    if x_api_key and hmac.compare_digest(x_api_key, settings.api_key):
        return
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Provide a valid API key or a signed download token",
    )
