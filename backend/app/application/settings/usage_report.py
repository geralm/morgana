from __future__ import annotations

import zoneinfo
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.domain.models.enums import Capability
from app.domain.models.filter import Filter, FilterOp
from app.ports.read_views import IReadViews, IUsageReads
from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass(frozen=True)
class CapabilityUsage:
    capability: Capability
    calls: int
    tokens_in: int
    tokens_out: int
    cost_estimate_micros: int | None     # None when no call had a price (DL-39)
    calls_without_price: int


@dataclass(frozen=True)
class UsageSummary:
    """`GET /settings/usage?month=YYYY-MM` (architecture.md §7). Cost in millionths of `currency`."""

    month: str
    currency: str | None
    capabilities: list[CapabilityUsage] = field(default_factory=list)


class UsageReport:
    """Token and cost totals per capability for one month, in the owner's time zone (DL-26).

    Not a financial figure about the owner's money: it describes the app's own provider calls.
    """

    def __init__(self, units: IReadViews[IUsageReads]) -> None:
        self._units = units

    async def month(self, month: str) -> Result[UsageSummary, ErrorDetail]:
        try:
            year, number = (int(part) for part in month.split("-"))
            first = datetime(year, number, 1)
        except (ValueError, TypeError):
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", "month must be YYYY-MM."))
        next_month = datetime(year + number // 12, number % 12 + 1, 1)
        async with self._units.read() as uow:
            settings = await uow.settings.get()
            if not settings.is_success:
                return settings.propagate()
            zone = zoneinfo.ZoneInfo(settings.value.timezone) if settings.value and settings.value.timezone else timezone.utc
            start = first.replace(tzinfo=zone).astimezone(timezone.utc)
            end = next_month.replace(tzinfo=zone).astimezone(timezone.utc)
            rows = await uow.usage.find(Filter.all().and_("at", FilterOp.GE, start).and_("at", FilterOp.LT, end))
        if not rows.is_success:
            return rows.propagate()
        totals: list[CapabilityUsage] = []
        for capability in Capability:
            mine = [r for r in rows.value if r.capability is capability]
            if not mine:
                continue
            priced = [r.cost_estimate_micros for r in mine if r.cost_estimate_micros is not None]
            totals.append(CapabilityUsage(capability, len(mine), sum(r.tokens_in for r in mine),
                                          sum(r.tokens_out for r in mine), sum(priced) if priced else None,
                                          len(mine) - len(priced)))
        return Result.ok(UsageSummary(month=f"{year:04d}-{number:02d}",
                                      currency=settings.value.home_currency if settings.value else None,
                                      capabilities=totals))
