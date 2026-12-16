"""Commands on movements and links (operations.md §3). Plain data; amounts are int minor units."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, ClassVar

from app.application.operations.command_policy import CommandPolicy
from app.domain.models.enums import (
    AccountSource,
    CurrencyChoice,
    EvidenceKind,
    LinkKind,
    MovementType,
    PackageSizeUnit,
    ValueSource,
    ValueStatus,
)


@dataclass(frozen=True, kw_only=True)
class NewItem:
    original_text: str
    quantity: Decimal | None = None
    quantity_status: ValueStatus | None = None
    unit_price_minor: int | None = None
    unit_price_status: ValueStatus | None = None
    line_total_minor: int | None = None
    line_total_status: ValueStatus | None = None
    discount_minor: int | None = None
    package_size_value: Decimal | None = None
    package_size_unit: PackageSizeUnit | None = None
    category_id: str | None = None
    category_source: ValueSource | None = None
    category_status: ValueStatus | None = None
    tag_ids: list[str] = field(default_factory=list)
    # DL-75: the agent's choice among active catalog ids for a product with no hint; only pre-selected on
    # the classification card, never assigned by registering (FR-CLS-7).
    suggested_category_id: str | None = None


@dataclass(frozen=True, kw_only=True)
class NewReceiptDiscount:
    amount_minor: int
    original_text: str | None = None


@dataclass(frozen=True, kw_only=True)
class NewEvidence:
    document_id: str
    kind: EvidenceKind
    item_position: int | None = None   # 1-based position in `items`, when the evidence supports one item
    page: int | None = None
    field: str = "*"
    source_text: str | None = None


@dataclass(frozen=True, kw_only=True)
class NewMovement:
    """A movement to register. `account_id=None` means the default account (FR-EXT-6)."""

    type: MovementType
    type_status: ValueStatus = ValueStatus.CONFIRMED
    date: dt.date | None = None
    date_status: ValueStatus
    amount_minor: int | None = None
    amount_status: ValueStatus
    original_amount_text: str | None = None
    currency_choice: CurrencyChoice | None = None
    # A foreign currency read on a document (FR-EXT-7): the sign or code, and the printed total read as a
    # plain number for "keep as is". Not stored as such: they decide the currency choice or its card.
    foreign_currency: str | None = None
    foreign_as_is_minor: int | None = None
    account_id: str | None = None
    account_source: AccountSource = AccountSource.DEFAULT
    counter_account_id: str | None = None
    merchant: str | None = None
    merchant_status: ValueStatus | None = None
    category_id: str | None = None
    category_source: ValueSource | None = None
    category_status: ValueStatus | None = None
    suggested_category_id: str | None = None   # DL-75: for a movement without products, as on items
    separate_override: bool = False
    separate_from: list[str] = field(default_factory=list)   # DL-65: movements this must never be matched with
    # FR-MOV-2/3: a refund or reimbursement names the expense(s) it may belong to. One → linked;
    # several → an `ambiguous_reference` card asks which (DL-67).
    links_to: list[str] = field(default_factory=list)
    note: str | None = None
    items: list[NewItem] = field(default_factory=list)
    receipt_discounts: list[NewReceiptDiscount] = field(default_factory=list)
    evidence: list[NewEvidence] = field(default_factory=list)   # optional (DL-23)
    tag_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True, kw_only=True)
class RegisterMovementsCommand:
    name: ClassVar[str] = "register_movements"
    movements: list[NewMovement]


@dataclass(frozen=True, kw_only=True)
class AttachEvidenceCommand:
    """FR-DUP-3, INV-4: a new input is more evidence of an existing movement. `incoming` is what the input
    says; it fills only what the movement lacks (DL-69) and its evidence is added."""

    name: ClassVar[str] = "attach_evidence"
    movement_id: str
    incoming: NewMovement


@dataclass(frozen=True, kw_only=True)
class EditFieldsCommand:
    """Changes field values of a movement or an item. `changes` holds plain JSON values."""

    name: ClassVar[str] = "edit_fields"
    record_type: str          # "movement" | "item"
    record_id: str
    changes: dict[str, Any]
    # DL-154: fields the owner emptied on purpose: stored empty with no status ("not known", e.g. a quantity that
    # then counts as 1), not as an unread value waiting for completion (pending)
    not_given: list[str] = field(default_factory=list)


@dataclass(frozen=True, kw_only=True)
class ReplaceItemsCommand:
    """DL-159: the products of a movement become those another document read; the old ones are soft-deleted."""

    name: ClassVar[str] = "replace_items"
    movement_id: str
    items: list[NewItem]


@dataclass(frozen=True, kw_only=True)
class SetTypeCommand:
    name: ClassVar[str] = "set_type"
    movement_id: str
    type: MovementType
    counter_account_id: str | None = None


@dataclass(frozen=True, kw_only=True)
class SoftDeleteCommand:
    name: ClassVar[str] = "soft_delete"
    movement_ids: list[str]


@dataclass(frozen=True, kw_only=True)
class RestoreCommand:
    name: ClassVar[str] = "restore"
    movement_ids: list[str]


@dataclass(frozen=True, kw_only=True)
class LinkCommand:
    name: ClassVar[str] = "link"
    policy: ClassVar[CommandPolicy] = CommandPolicy(proposes_on=frozenset({"VAL-2"}))
    kind: LinkKind
    from_movement_id: str        # the refund or reimbursement
    to_movement_id: str          # the expense
    confirmed_over_limit: bool = False   # VAL-2: only the owner may set it (DL-8)


@dataclass(frozen=True, kw_only=True)
class UnlinkCommand:
    name: ClassVar[str] = "unlink"
    link_id: str
