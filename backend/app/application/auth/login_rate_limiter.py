from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta

from app.shared.clock import Clock


class LoginRateLimiter:
    """At most 5 failed logins per minute (architecture.md §5, DL-40).

    One owner, one counter for the whole instance: after 5 failures within a minute every login
    is refused until the oldest failure is a minute old. In memory: a restart clears it.
    """

    MAX_FAILURES = 5
    WINDOW = timedelta(minutes=1)

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._failures: deque[datetime] = deque()

    def retry_after_seconds(self) -> int:
        """0 when a login may be tried now."""
        self._forget_old()
        if len(self._failures) < self.MAX_FAILURES:
            return 0
        wait = self._failures[0] + self.WINDOW - self._clock.now()
        return max(1, int(wait.total_seconds()) + 1)

    def record_failure(self) -> None:
        self._failures.append(self._clock.now())

    def _forget_old(self) -> None:
        oldest_allowed = self._clock.now() - self.WINDOW
        while self._failures and self._failures[0] <= oldest_allowed:
            self._failures.popleft()
