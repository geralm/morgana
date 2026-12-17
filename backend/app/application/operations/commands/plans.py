"""Plan executor bookkeeping (FR-MOD-3, OPS-2): only the `plan_executor` actor sends these."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar

from app.application.operations.command_policy import CommandPolicy, Runner
from app.domain.models.enums import PlanStatus


@dataclass(frozen=True, kw_only=True)
class InvalidatePlanStepCommand:
    """A step whose records changed since the plan: a `plan_step_invalidated` card holding the step's command."""

    name: ClassVar[str] = "invalidate_plan_step"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.PLAN_EXECUTOR)
    plan_id: str
    step_id: str
    changed_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True, kw_only=True)
class RecordPlanOutcomeCommand:
    """The plan ran: its status and each step's outcome (DL-114)."""

    name: ClassVar[str] = "record_plan_outcome"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.PLAN_EXECUTOR)
    plan_id: str
    status: PlanStatus
    outcome: dict[str, Any] = field(default_factory=dict)
