from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any


class UserStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"   # kept for later (no route sets it yet): a disabled user cannot log in


class IdentityProvider(StrEnum):
    """How a user proves who they are (DL-173). OAuth providers join as new members, each one a new identity row."""

    PASSWORD = "password"


@dataclass(frozen=True, kw_only=True)
class User:
    """A person who logs in (DL-173). Ways to log in are `UserIdentity` rows, so one user can have a password today
    and an OAuth login later. Nothing is scoped by user yet: the instance still has one owner."""

    id: str
    email: str | None             # lowercased, unique; None only for an owner moved from before DL-173
    created_at: datetime
    updated_at: datetime
    status: UserStatus = UserStatus.ACTIVE
    display_name: str | None = None
    avatar_url: str | None = None
    email_verified_at: datetime | None = None   # for password recovery, later
    last_login_at: datetime | None = None
    system_metadata: dict[str, Any] = field(default_factory=dict)   # for the system's own later use; empty for now


@dataclass(frozen=True, kw_only=True)
class UserIdentity:
    """One way a user logs in (DL-173). `(provider, subject)` is unique: for a password the subject is the email,
    for an OAuth provider its own user id. Only a password has a secret, stored as an argon2id hash with its salt."""

    id: str
    user_id: str
    provider: IdentityProvider
    subject: str
    created_at: datetime
    secret_hash: str | None = None
    last_used_at: datetime | None = None


@dataclass(frozen=True, kw_only=True)
class Owner:
    """The one owner of an instance set up before DL-173. Read once at start and moved to a `User`
    (`OwnerToUserMove`); nothing else uses it."""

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
    user_id: str | None = None    # DL-173; None only until `OwnerToUserMove` has run
