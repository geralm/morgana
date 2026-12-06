from __future__ import annotations

import logging
from dataclasses import dataclass

from app.domain.models.enums import Capability
from app.domain.models.usage import UsageRecord
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.id_generator import IdGenerator

_logger = logging.getLogger("app.llm")


@dataclass(frozen=True)
class ProviderIdentity:
    """Who is called and at what price (per million tokens, in micros of the home currency, DL-39)."""

    capability: Capability
    provider: str
    model: str
    price_in_micros: int | None = None
    price_out_micros: int | None = None


class UsageRecorder:
    """Writes one `usage` row per provider call and one content-free log line (AD-21, DL-41)."""

    def __init__(self, units: IUnitOfWorkFactory, clock: Clock, ids: IdGenerator) -> None:
        self._units = units
        self._clock = clock
        self._ids = ids

    async def record(self, who: ProviderIdentity, tokens_in: int, tokens_out: int, duration_ms: int) -> None:
        cost = self.cost(who, tokens_in, tokens_out)
        _logger.info("llm_call", extra={"fields": {
            "capability": who.capability.value, "provider": who.provider, "model": who.model,
            "tokens_in": tokens_in, "tokens_out": tokens_out, "cost_estimate_micros": cost, "duration_ms": duration_ms}})
        row = UsageRecord(id=self._ids.new_id(), capability=who.capability, provider=who.provider, model=who.model,
                          tokens_in=tokens_in, tokens_out=tokens_out, cost_estimate_micros=cost, at=self._clock.now())
        async with self._units.begin() as uow:
            added = await uow.usage.add(row)
            committed = await uow.commit() if added.is_success else added
        if not committed.is_success:
            _logger.warning("usage_not_recorded", extra={"fields": {"code": committed.error_details.code}})

    @staticmethod
    def cost(who: ProviderIdentity, tokens_in: int, tokens_out: int) -> int | None:
        """Millionths of the currency unit, rounded half up; None when no price is set (DL-39)."""
        if who.price_in_micros is None and who.price_out_micros is None:
            return None
        per_million = tokens_in * (who.price_in_micros or 0) + tokens_out * (who.price_out_micros or 0)
        return (per_million + 500_000) // 1_000_000
