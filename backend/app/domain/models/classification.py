from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.domain.models.enums import HintKeyType, HintStrength, Lifecycle


@dataclass(frozen=True, kw_only=True)
class EquivalenceGroup:
    """A user-confirmed product grouping (data-schema.md §3, FR-CLS-9)."""

    id: str
    name: str
    lifecycle: Lifecycle = Lifecycle.ACTIVE
    version: int = 1


@dataclass(frozen=True, kw_only=True)
class EquivalenceMember:
    id: str
    group_id: str
    item_text_norm: str


@dataclass(frozen=True, kw_only=True)
class Hint:
    """Learned classification knowledge (data-schema.md §3 `hint`, FR-CLS-4). Never changes records (INV-6)."""

    id: str
    key_type: HintKeyType
    key_norm: str
    category_id: str
    strength: HintStrength
    origin_record_id: str | None = None
    confirmations: int = 0
    embedding_json: str | None = None   # JSON text of the vector (optional similarity search)
    lifecycle: Lifecycle = Lifecycle.ACTIVE
    created_at: datetime
    updated_at: datetime
