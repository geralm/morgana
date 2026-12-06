from __future__ import annotations

from dataclasses import dataclass, field
import datetime as dt
from datetime import datetime
from decimal import Decimal

from app.domain.models.enums import (
    AccountSource,
    CurrencyChoice,
    DecidedBy,
    Lifecycle,
    LinkKind,
    MovementType,
    PackageSizeUnit,
    ValueSource,
    ValueStatus,
)


@dataclass(frozen=True, kw_only=True)
class Movement:
    """One money event (data-schema.md §3 `movement`, INV-1).

    Amounts are integer minor units of the home currency, always positive; the
    type gives the direction (VAL-1). A pending value is empty and has status
    `pending` (FR-EXT-4).
    """

    id: str
    type: MovementType
    type_status: ValueStatus
    date: dt.date | None = None  # `dt.date`: the field name shadows the type inside the class
    date_status: ValueStatus
    amount_minor: int | None = None
    amount_status: ValueStatus
    original_amount_text: str | None = None      # foreign amount as read (FR-EXT-7)
    currency_choice: CurrencyChoice | None = None
    account_id: str
    account_source: AccountSource                # FR-EXT-6, §4.4
    counter_account_id: str | None = None        # transfers only (INV-1)
    merchant: str | None = None
    merchant_status: ValueStatus | None = None
    category_id: str | None = None               # only when the movement has no items (FR-CLS-3)
    category_source: ValueSource | None = None
    category_status: ValueStatus | None = None
    decided_by: DecidedBy | None = None
    separate_override: bool = False              # FR-DUP-3
    separate_from_json: list[str] = field(default_factory=list)   # DL-65: movements it must never be matched with
    note: str | None = None
    lifecycle: Lifecycle = Lifecycle.ACTIVE
    version: int = 1
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, kw_only=True)
class Item:
    """One product line of a receipt or invoice, as printed (data-schema.md §3 `item`, FR-EXT-2).

    A status is empty when the value is not printed at all; `pending` when it is
    printed but could not be read.
    """

    id: str
    movement_id: str
    position: int
    original_text: str
    quantity: Decimal | None = None
    quantity_status: ValueStatus | None = None
    unit_price_minor: int | None = None
    unit_price_status: ValueStatus | None = None
    line_total_minor: int | None = None
    line_total_status: ValueStatus | None = None
    discount_minor: int | None = None            # only when unambiguously linked (FR-EXT-3)
    package_size_value: Decimal | None = None    # only when printed
    package_size_unit: PackageSizeUnit | None = None
    category_id: str | None = None
    category_source: ValueSource | None = None
    category_status: ValueStatus | None = None
    decided_by: DecidedBy | None = None
    lifecycle: Lifecycle = Lifecycle.ACTIVE
    version: int = 1
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, kw_only=True)
class ReceiptDiscount:
    """A discount not tied to one line (data-schema.md §3 `receipt_discount`, FR-EXT-3)."""

    id: str
    movement_id: str
    amount_minor: int
    original_text: str | None = None
    lifecycle: Lifecycle = Lifecycle.ACTIVE
    version: int = 1


@dataclass(frozen=True, kw_only=True)
class ItemTag:
    """A tag (a category of kind `tag`) on an item (data-schema.md §3, DL-13)."""

    id: str
    item_id: str
    category_id: str
    source: ValueSource
    created_at: datetime


@dataclass(frozen=True, kw_only=True)
class MovementTag:
    """A tag (a category of kind `tag`) on a movement (data-schema.md §3, DL-13)."""

    id: str
    movement_id: str
    category_id: str
    source: ValueSource
    created_at: datetime


@dataclass(frozen=True, kw_only=True)
class Link:
    """Refund or reimbursement → its expense (data-schema.md §3 `link`, FR-MOV-2).

    Extra evidence of the same purchase is an `Evidence` row, not a link (INV-4).
    """

    id: str
    kind: LinkKind
    from_movement_id: str   # the refund or reimbursement
    to_movement_id: str     # the expense
    decided_by: DecidedBy
    lifecycle: Lifecycle = Lifecycle.ACTIVE
    version: int = 1
    created_at: datetime
    updated_at: datetime
