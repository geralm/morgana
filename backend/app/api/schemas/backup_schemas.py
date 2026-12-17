from __future__ import annotations

from typing import Literal

from app.api.schemas.api_model import ApiModel


class BackupCounts(ApiModel):
    movements: int
    documents: int
    messages: int
    files: int


class CurrentCounts(ApiModel):
    movements: int
    documents: int
    messages: int


class RestorePreview(ApiModel):
    """`POST /api/restore/prepare` (DL-157): what a backup holds against what it would replace."""

    id: str
    created_at: str | None
    backup: BackupCounts
    current: CurrentCounts
    expires_at: str


class Restored(ApiModel):
    restored: bool


class PurgePreview(ApiModel):
    """`POST /api/purge/prepare` (DL-152): what deleting the account removes."""

    id: str
    scope: Literal["account"]
    movements: int
    documents: int
    messages: int
    expires_at: str


class Purged(ApiModel):
    deleted: bool
