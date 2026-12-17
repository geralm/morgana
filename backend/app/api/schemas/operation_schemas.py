from __future__ import annotations

from typing import Any, Literal

from app.api.schemas.api_model import ApiModel
from app.api.schemas.card_schemas import ReviewCard

OperationStatusText = Literal["committed", "proposed", "preview", "no_change"]


class RecordChange(ApiModel):
    """One record a preview would change: its state before and after (FR-EDT-6)."""

    record_type: str
    record_id: str
    action: str | None = None
    before: dict[str, Any] | None
    after: dict[str, Any] | None


class ImpactSummaryView(ApiModel):
    """FR-EDT-6 / DL-20: what an operation group touched."""

    records_affected: int
    total_amount_minor: int
    pending_amounts: int
    user_reviewed: int
    links_removed: int
    removed_link_ids: list[str]


class OperationAnswer(ApiModel):
    """What the operations layer returns for one command (operations.md §1 step 6)."""

    status: OperationStatusText
    mode: Literal["planning", "pilot", "automatic"]
    group_id: str | None
    data_version: int | None
    created_ids: list[str]
    updated_ids: list[str]
    review_item_ids: list[str]
    summary: ImpactSummaryView
    changes: list[RecordChange]
    details: dict[str, Any]


class WriteResult(ApiModel):
    """A dashboard write's answer (FR-DSH-2): the operation result and the cards it opened (DL-120)."""

    status: OperationStatusText
    group_id: str | None
    created_ids: list[str]
    updated_ids: list[str]
    details: dict[str, Any]
    changes: list[RecordChange]
    cards: list[ReviewCard]
