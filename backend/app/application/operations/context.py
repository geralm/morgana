from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.domain.models.enums import Actor, Mode, TriggerType


@dataclass(frozen=True)
class Context:
    """Who is writing and why (operations.md §1).

    The mode is not passed in: `OperationsService` reads it from settings at
    execution time, so a caller can never claim a different mode (NFR-1).
    """

    actor: Actor
    trigger_type: TriggerType
    trigger_id: str | None = None
    group_label: str | None = None   # set for bulk operations (FR-EDT-6)


@dataclass(frozen=True)
class ImpactSummary:
    """FR-EDT-6 / DL-20 summary of one operation group. Also reports links removed (FR-EDT-5)."""

    records_affected: int = 0            # movements created, changed, deleted or restored
    total_amount_minor: int = 0          # their confirmed or user-provided amounts
    pending_amounts: int = 0             # affected movements whose amount is pending
    user_reviewed: int = 0
    links_removed: int = 0
    removed_link_ids: tuple[str, ...] = ()


class OperationStatus(Enum):
    COMMITTED = "committed"
    PROPOSED = "proposed"     # turned into a review item (Pilot, or a proposal in every mode)
    PREVIEW = "preview"       # computed and discarded: nothing was written (FR-EDT-4)
    NO_CHANGE = "no_change"


@dataclass(frozen=True)
class OperationResult:
    """What `OperationsService.execute` returns (operations.md §1 step 6)."""

    status: OperationStatus
    mode: Mode
    group_id: str | None = None
    data_version: int | None = None
    created_ids: tuple[str, ...] = ()
    updated_ids: tuple[str, ...] = ()
    review_item_ids: tuple[str, ...] = ()
    summary: ImpactSummary = field(default_factory=ImpactSummary)
    changes: tuple[dict[str, Any], ...] = ()      # preview only: record type, id, before and after
    details: dict[str, Any] = field(default_factory=dict)
