from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.domain.models.enums import AccountCreatedBy, AccountKind, Lifecycle


@dataclass(frozen=True, kw_only=True)
class Account:
    """Where money lives or is paid from (data-schema.md §3 `account`)."""

    id: str
    name: str
    kind: AccountKind
    identifier: str | None = None  # a user label or the last 4 digits only (INV-10)
    created_by: AccountCreatedBy
    lifecycle: Lifecycle = Lifecycle.ACTIVE
    version: int = 1
    created_at: datetime
    updated_at: datetime
