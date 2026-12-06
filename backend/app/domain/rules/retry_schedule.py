from __future__ import annotations

from datetime import datetime, timedelta

from app.shared.result import ErrorDetail


class RetrySchedule:
    """DL-139: an input the AI provider did not answer is retried 1, 5 and 15 minutes after a failure, then every
    hour, until 1 hour after its first failure (DL-146); then it waits for the owner. Fixed in code."""

    CODE = "provider_unavailable"
    TEXT = "The AI provider did not answer. It is retried automatically."
    DELAYS = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15))
    EVERY = timedelta(hours=1)
    WINDOW = timedelta(hours=1)

    @staticmethod
    def retryable(error: ErrorDetail | None) -> bool:
        """A provider failure that trying later can fix (timeout, rate limit, connection, server error)."""
        return error is not None and error.code == "provider_failure" and bool(error.details.get("retryable"))

    def next_try(self, attempts: int, failed_at: datetime) -> datetime:
        """When to try again after the `attempts`-th failure (1 = the first), counted from that failure."""
        index = attempts - 1
        return failed_at + (self.DELAYS[index] if 0 <= index < len(self.DELAYS) else self.EVERY)

    def expired(self, first_failed_at: datetime, now: datetime) -> bool:
        return now - first_failed_at >= self.WINDOW
