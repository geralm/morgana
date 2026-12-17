from __future__ import annotations

from typing import Literal

from app.api.schemas.api_model import ApiModel


class UnprocessedItem(ApiModel):
    """An input, or part of one, that could not be processed (FR-ERR-2)."""

    id: str
    document_id: str
    part: str
    reason_code: str
    reason_text: str
    status: Literal["open", "retried", "resolved_manually", "dismissed"]
    created_at: str
    updated_at: str
    filename: str | None
    kind: str | None
    message_id: str | None
    has_file: bool


class UnprocessedList(ApiModel):
    items: list[UnprocessedItem]
    open_count: int


class UnprocessedClosed(ApiModel):
    item: UnprocessedItem | None
    operation_group_id: str | None
