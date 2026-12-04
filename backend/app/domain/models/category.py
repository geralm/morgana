from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.domain.models.enums import CategoryKind, CategoryOrigin, Lifecycle


@dataclass(frozen=True, kw_only=True)
class Category:
    """An authorized category or tag (data-schema.md §3 `category`, INV-7)."""

    id: str
    name: str
    parent_id: str | None = None
    kind: CategoryKind = CategoryKind.CATEGORY
    origin: CategoryOrigin
    lifecycle: Lifecycle = Lifecycle.ACTIVE
    version: int = 1
    created_at: datetime
    updated_at: datetime
