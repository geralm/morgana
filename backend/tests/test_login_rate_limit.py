"""AD-17 / DL-40: at most 5 failed logins per minute for the instance."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.application.auth.login_rate_limiter import LoginRateLimiter
from app.shared.clock import FixedClock


def test_sixth_failed_login_within_a_minute_is_refused(api) -> None:  # type: ignore[no-untyped-def]
    api.setup_owner("csv")
    browser = api.new_client()
    for _ in range(5):
        assert api.login(browser, "wrong password").status_code == 401
    refused = api.login(browser, "wrong password")
    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "too_many_attempts"
    # The right password is refused too until the window passes: the limit is per instance.
    assert api.login(browser).status_code == 429


def test_logins_are_allowed_again_once_the_oldest_failure_is_a_minute_old() -> None:
    clock = FixedClock(datetime(2026, 12, 4, 10, tzinfo=timezone.utc))
    limiter = LoginRateLimiter(clock)
    for _ in range(5):
        limiter.record_failure()
    assert limiter.retry_after_seconds() > 0
    clock.set(clock.now() + timedelta(seconds=59))
    assert limiter.retry_after_seconds() > 0
    clock.set(clock.now() + timedelta(seconds=1))
    assert limiter.retry_after_seconds() == 0
