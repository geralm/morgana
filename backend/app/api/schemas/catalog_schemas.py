from __future__ import annotations

from typing import Literal

from app.api.schemas.api_model import ApiModel


class CatalogEntry(ApiModel):
    """One category or tag (FR-CLS-1); tags carry a stable colour slot (DL-150)."""

    id: str
    name: str
    parent_id: str | None
    kind: Literal["category", "tag"]
    origin: Literal["standard", "user"]
    active: bool
    color_slot: int | None


class CategoryList(ApiModel):
    categories: list[CatalogEntry]


class HintEntry(ApiModel):
    """One learned hint (Settings › Learned categories, FR-CLS-6, DL-80)."""

    id: str
    key_type: Literal["item_text", "merchant"]
    text: str
    category_id: str
    confirmations: int
    updated_at: str


class HintList(ApiModel):
    hints: list[HintEntry]


class AccountView(ApiModel):
    id: str
    name: str
    kind: Literal["bank", "card", "cash", "other"]
    identifier: str | None
    created_by: str
    active: bool
    default: bool
    version: int


class AccountList(ApiModel):
    accounts: list[AccountView]


class EquivalenceGroupView(ApiModel):
    id: str
    name: str
    item_texts: list[str]
    version: int


class EquivalenceList(ApiModel):
    groups: list[EquivalenceGroupView]
