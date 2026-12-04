"""Owner decisions on agent proposals until the review cards of Epic 3 (DL-42)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True, kw_only=True)
class ApproveProposalCommand:
    """Runs the stored command of an open proposal as an approved proposal, validated again now."""

    name: ClassVar[str] = "approve_proposal"
    review_item_id: str


@dataclass(frozen=True, kw_only=True)
class RejectProposalCommand:
    name: ClassVar[str] = "reject_proposal"
    review_item_id: str
