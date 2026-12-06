from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, kw_only=True)
class Owner:
    """The one owner of the instance (data-schema.md §3 `owner`, AD-12, AD-17)."""

    id: str
    password_hash: str
    created_at: datetime


@dataclass(frozen=True, kw_only=True)
class Session:
    """A login session (data-schema.md §3 `session`). Only a hash of the token is stored."""

    id: str
    token_hash: str
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime          # sliding, 90 days (DL-40)
    user_agent: str | None = None
    revoked: bool = False
