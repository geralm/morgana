"""Decisions on review cards (operations.md §3 `resolve_review`, FR-REV-1–6, OPS-4)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar


@dataclass(frozen=True, kw_only=True)
class ResolveReviewCommand:
    """Applies the chosen option of an open card. `card_version` must equal the current one (OPS-4).

    From the agent it always becomes a confirmation card (DL-51).
    """

    name: ClassVar[str] = "resolve_review"
    review_item_id: str
    card_version: int
    option_id: str


@dataclass(frozen=True, kw_only=True)
class DecisionChoice:
    review_item_id: str
    option_id: str


@dataclass(frozen=True, kw_only=True)
class DecideReviewCommand:
    """Automatic Mode (FR-DUP-4, FR-MOV-3, FR-CLS-7, DL-101): the agent settles open cards itself by choosing one
    option of each. The chosen options and the closed cards form one group, marked "decided by agent", undoable on
    its own: one decision (a match, a reference, or the classification of one movement)."""

    name: ClassVar[str] = "decide_review"
    choices: list[DecisionChoice]


@dataclass(frozen=True, kw_only=True)
class DismissReviewCommand:
    """Sets an open card aside without a decision (DL-53)."""

    name: ClassVar[str] = "dismiss_review"
    review_item_id: str


@dataclass(frozen=True, kw_only=True)
class BatchChoice:
    review_item_id: str
    card_version: int
    option_id: str


@dataclass(frozen=True, kw_only=True)
class ResolveBatchCommand:
    """Resolves several classification cards at once (FR-REV-6); any other kind refuses the whole batch."""

    name: ClassVar[str] = "resolve_batch"
    choices: list[BatchChoice] = field(default_factory=list)


@dataclass(frozen=True, kw_only=True)
class RecordReviewReminderCommand:
    """System bookkeeping: when the review reminder was last given (FR-REV-7, DL-50)."""

    name: ClassVar[str] = "record_review_reminder"
