from __future__ import annotations

from datetime import datetime

from app.domain.models.filter import Filter, FilterOp
from app.domain.models.usage import TurnMetric
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.result import ErrorDetail, Result


class TurnMetrics:
    """Records how each chat reply went (DL-178): outcome, steps, time, tokens; never content (AD-21). Turns run one
    at a time, so a turn's tokens are the provider calls recorded between its start and its end."""

    def __init__(self, units: IUnitOfWorkFactory, clock: Clock) -> None:
        self._units = units
        self._clock = clock

    def start(self) -> datetime:
        return self._clock.now()

    async def record(self, reply_id: str, since: datetime, outcome: str, failure_reason: str | None,
                     steps: list[str], duration_ms: int, cards: int, files: int) -> Result[None, ErrorDetail]:
        async with self._units.begin() as uow:
            calls = await uow.usage.find(Filter.all().and_("at", FilterOp.GE, since))
            if not calls.is_success:
                return calls.propagate()
            added = await uow.turn_metrics.add(TurnMetric(
                id=reply_id, at=self._clock.now(), outcome=outcome, failure_reason=failure_reason, steps=steps,
                duration_ms=duration_ms, tokens_in=sum(c.tokens_in for c in calls.value),
                tokens_out=sum(c.tokens_out for c in calls.value), cards=cards, files=files))
            committed = await uow.commit() if added.is_success else added
        return committed if not committed.is_success else Result.ok(None)
