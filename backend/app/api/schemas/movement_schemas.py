from __future__ import annotations

from typing import Any, Literal

from app.api.schemas.api_model import ApiModel

MovementTypeText = Literal["expense", "income", "transfer", "refund", "reimbursement"]


class MovementRow(ApiModel):
    """One row of the movements list (FR-DSH-1, DL-123)."""

    id: str
    type: MovementTypeText
    date: str | None
    date_status: str
    amount_minor: int | None
    amount_status: str
    merchant: str | None
    note: str | None
    account_id: str
    account: str | None
    category_id: str | None
    category: str | None
    category_source: str | None
    decided_by: Literal["agent", "user"] | None
    lifecycle: Literal["active", "deleted"]
    item_count: int
    pending: bool
    resolved: int   # DL-184: needed values given, of `needed`
    needed: int
    version: int


class MovementPage(ApiModel):
    movements: list[MovementRow]
    next_offset: int | None


class MovementItem(ApiModel):
    """One product line, values in minor units; a value not read is empty with status `pending` (FR-EXT-4)."""

    id: str
    position: int
    text: str
    quantity: str | None
    quantity_status: str | None
    unit_price_minor: int | None
    unit_price_status: str | None
    line_total_minor: int | None
    line_total_status: str | None
    discount_minor: int | None
    package_size: str | None
    category_id: str | None
    category: str | None
    category_source: str | None
    category_status: str | None
    decided_by: str | None
    tags: list[str]
    lifecycle: str
    version: int


class MovementBrief(ApiModel):
    id: str
    type: MovementTypeText
    date: str | None
    amount_minor: int | None
    merchant: str | None
    note: str | None
    lifecycle: str


class MovementLink(ApiModel):
    id: str
    kind: str
    decided_by: str
    role: Literal["from", "to"]
    other: MovementBrief | None


class MovementEvidence(ApiModel):
    id: str
    document_id: str
    item_id: str | None
    kind: str
    page: int | None
    field: str
    source_text: str | None


class ReceiptDiscount(ApiModel):
    id: str
    amount_minor: int
    text: str | None


class FieldChange(ApiModel):
    before: Any
    after: Any


class HistoryEntry(ApiModel):
    """One audit entry (FR-EDT-3), newest first; `changes` only for updates."""

    id: str
    at: str
    action: str
    record_type: str
    record_id: str
    actor: str
    mode: str
    trigger_type: str
    group_id: str
    group_label: str | None
    undone: bool
    version: int | None
    changes: dict[str, FieldChange]


class HistoryList(ApiModel):
    entries: list[HistoryEntry]


class MovementDetail(MovementRow):
    """A movement with its products, discounts, links, evidence and history."""

    type_status: str
    merchant_status: str | None
    original_amount_text: str | None
    currency_choice: str | None
    counter_account_id: str | None
    counter_account: str | None
    category_status: str | None
    tags: list[str]
    items: list[MovementItem]
    discounts: list[ReceiptDiscount]
    links: list[MovementLink]
    evidence: list[MovementEvidence]
    history: list[HistoryEntry]
    created_at: str
    updated_at: str


class MovementAnswer(ApiModel):
    movement: MovementDetail


ItemFieldProblem = Literal["line_total_required", "invalid_amount", "invalid_quantity"]


class ItemCheck(ApiModel):
    """`POST /api/items/{id}/check` (DL-154): each field's problem and the totals warning, nothing saved."""

    fields: dict[Literal["line_total", "unit_price", "quantity"], ItemFieldProblem]
    line_total_minor: int | None
    unit_price_minor: int | None
    quantity: str | None
    expected_minor: int | None
