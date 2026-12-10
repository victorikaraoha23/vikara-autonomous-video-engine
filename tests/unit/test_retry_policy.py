from __future__ import annotations

import pytest

from engine.orchestration.retry import (
    MAX_DELAY_SECONDS,
    PermanentJobError,
    backoff_delay,
    is_permanent,
    should_retry,
)


def test_backoff_grows_exponentially():
    first = backoff_delay(1)
    second = backoff_delay(2)
    third = backoff_delay(3)
    assert 0 < first <= 2.0
    assert 1.0 <= second <= 4.0
    assert 4.0 <= third <= 8.0


def test_backoff_is_capped():
    assert backoff_delay(20) <= MAX_DELAY_SECONDS


def test_backoff_has_jitter():
    values = {round(backoff_delay(3), 3) for _ in range(20)}
    assert len(values) > 1


def test_permanent_errors_never_retry():
    exc = PermanentJobError("invalid input")
    assert is_permanent(exc)
    assert not should_retry(1, 5, exc)


def test_transient_errors_retry_within_budget():
    exc = RuntimeError("blender crashed")
    assert not is_permanent(exc)
    assert should_retry(1, 3, exc)
    assert should_retry(2, 3, exc)
    assert not should_retry(3, 3, exc)


def test_permanent_error_is_just_an_exception():
    with pytest.raises(PermanentJobError):
        raise PermanentJobError("boom")
