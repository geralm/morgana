from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class Period:
    """An inclusive date range with its label; `partial` when it ends after today."""

    start: dt.date
    end: dt.date
    label: str        # "2026-12"
    partial: bool     # the current month, not over yet


class MonthPeriods:
    """"The last N months" (DL-88): N calendar months ending with the current one, which is partial."""

    def last(self, months: int, today: dt.date) -> list[Period]:
        out: list[Period] = []
        year, month = today.year, today.month
        for _ in range(months):
            end = dt.date(year, month, calendar.monthrange(year, month)[1])
            out.append(Period(dt.date(year, month, 1), end, f"{year:04d}-{month:02d}", end > today))
            year, month = (year - 1, 12) if month == 1 else (year, month - 1)
        return list(reversed(out))
