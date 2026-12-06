from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.domain.models.enums import PlanStatus


@dataclass(frozen=True, kw_only=True)
class Plan:
    """Planning Mode output (data-schema.md §3 `plan`, FR-MOD-2)."""

    id: str
    message_id: str | None = None
    steps_json: list[dict[str, Any]] = field(default_factory=list)  # each with step_id, depends_on
    summary: str = ""
    data_version: int
    status: PlanStatus = PlanStatus.DRAFT
    outcome_json: dict[str, Any] | None = None
    version: int = 1   # the plan card's version: a revision or a run raises it (DL-113, OPS-4)
    created_at: datetime
    updated_at: datetime
