"""Decisions on review cards (operations.md §3 `resolve_review`, FR-REV-1–6, OPS-4)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar

from app.application.operations.command_policy import CommandPolicy, Runner


@dataclass(frozen=True, kw_only=True)
class ResolveReviewCommand:
    """Applies the chosen option of an open card. `card_version` must equal the current one (OPS-4).

    From the agent it always becomes a confirmation card (DL-51).
    """

    name: ClassVar[str] = "resolve_review"
    policy: ClassVar[CommandPolicy] = CommandPolicy(resolves_card=True)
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
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.AUTOMATIC_AGENT)
    choices: list[DecisionChoice]


@dataclass(frozen=True, kw_only=True)
class ReviseDecisionCommand:
    """The owner's "Review" on an agent decision (DL-101, FR-MOD-5): another option of the card replaces the agent's
    choice, as one group. For a match or a reference the agent's group is undone first (`confirm_overwrite` after a
    preview when later changes would be overwritten, operations.md §6); a classification is simply set by the owner."""

    name: ClassVar[str] = "revise_decision"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.OWNER)
    review_item_id: str
    card_version: int
    option_id: str
    confirm_overwrite: bool = False


@dataclass(frozen=True, kw_only=True)
class DismissReviewCommand:
    """Sets an open card aside without a decision (DL-53)."""

    name: ClassVar[str] = "dismiss_review"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.OWNER)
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
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.OWNER)
    choices: list[BatchChoice] = field(default_factory=list)


@dataclass(frozen=True, kw_only=True)
class RecordReviewReminderCommand:
    """System bookkeeping: when the review reminder was last given (FR-REV-7, DL-50)."""

    name: ClassVar[str] = "record_review_reminder"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.SYSTEM)
