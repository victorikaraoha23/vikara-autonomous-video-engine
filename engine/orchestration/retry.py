from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

BASE_DELAY_SECONDS = 2.0
MAX_DELAY_SECONDS = 300.0


class PermanentJobError(Exception):
    """Raised for errors that retrying cannot fix (e.g. invalid input)."""


def backoff_delay(attempt: int, base: float = BASE_DELAY_SECONDS, cap: float = MAX_DELAY_SECONDS) -> float:
    """Exponential backoff with jitter, capped."""
    attempt = max(1, attempt)
    delay = min(cap, base * (2 ** (attempt - 1)))
    jittered = delay * (0.5 + random.random() * 0.5)
    return jittered


def next_attempt_at(attempt: int) -> datetime:
    return datetime.now(timezone.utc) + timedelta(seconds=backoff_delay(attempt))


def is_permanent(exc: BaseException) -> bool:
    return isinstance(exc, PermanentJobError)


def should_retry(attempts: int, max_attempts: int, exc: BaseException) -> bool:
    if is_permanent(exc):
        return False
    return attempts < max_attempts
