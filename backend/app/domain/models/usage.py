from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.domain.models.enums import Capability


@dataclass(frozen=True, kw_only=True)
class UsageRecord:
    """Tokens and estimated cost of one provider call (data-schema.md §3 `usage`, AD-21).

    The cost is in millionths of the home currency unit (DL-39); empty when no prices are set.
    """

    id: str
    capability: Capability
    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    cost_estimate_micros: int | None = None
    at: datetime
