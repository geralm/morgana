from __future__ import annotations

from dataclasses import dataclass, field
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


@dataclass(frozen=True, kw_only=True)
class TurnMetric:
    """How one chat reply went (DL-178), for anonymous diagnostics: never its text, amounts or other ids (AD-21).
    `id` is the reply's id; `steps` are activity keys (DL-175); tokens are the provider calls made during the turn."""

    id: str
    at: datetime
    outcome: str                     # "ok" or the failure code
    failure_reason: str | None = None   # a provider failure's reason (DL-176)
    steps: list[str] = field(default_factory=list)
    duration_ms: int
    tokens_in: int = 0
    tokens_out: int = 0
    cards: int = 0
    files: int = 0
