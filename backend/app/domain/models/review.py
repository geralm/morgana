from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.domain.models.enums import ReviewKind, ReviewStatus


@dataclass(frozen=True, kw_only=True)
class ReviewItem:
    """A decision waiting for the owner (data-schema.md §3 `review_item`, FR-REV-1)."""

    id: str
    kind: ReviewKind
    status: ReviewStatus = ReviewStatus.OPEN
    subject_json: dict[str, Any] = field(default_factory=dict)
    candidates_json: list[dict[str, Any]] = field(default_factory=list)
    proposed_operation_json: dict[str, Any] | None = None   # the exact command to run on approval
    batchable: bool = False                                  # True only for classification (FR-REV-6)
    card_version: int = 1                                    # FR-REV-5
    data_version: int                                        # global data version when created
    document_id: str | None = None
    message_id: str | None = None
    resolution_json: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None
