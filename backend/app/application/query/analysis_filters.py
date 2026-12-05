from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from app.domain.models.enums import DecidedBy, MovementType


@dataclass(frozen=True)
class Period:
    """An inclusive date range with its label; `partial` when it ends after today (DL-88)."""

    start: dt.date
    end: dt.date
    label: str
    partial: bool = False


@dataclass(frozen=True)
class AnalysisFilters:
    """The filters of operations.md §8, shared by every query (FR-ANA-9). Empty means "no filter".

    `text` (DL-70) selects a movement when its merchant, note or any product text contains it; `item_text`
    selects product lines only; `category_ids` includes subcategories of a parent; `tag_ids` matches a tag on
    the movement or on its products."""

    account: str | None = None                 # an account id or name
    text: str | None = None
    merchant: str | None = None
    item_text: str | None = None
    category_ids: tuple[str, ...] = ()
    tag_ids: tuple[str, ...] = ()
    types: tuple[MovementType, ...] = ()       # movements(); spending is always expenses (INV-3)
    decided_by: DecidedBy | None = None        # FR-ANA-6: what the assistant decided, on request
    extra: dict[str, str] = field(default_factory=dict, compare=False)   # labels for exports only

    @property
    def item_level(self) -> bool:
        """Filters that pick product lines rather than whole movements (data-schema.md §4)."""
        return bool(self.category_ids or self.tag_ids or self.item_text)
