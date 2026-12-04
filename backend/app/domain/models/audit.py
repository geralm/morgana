from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.domain.models.enums import Actor, AuditAction, Mode, TriggerType


@dataclass(frozen=True, kw_only=True)
class AuditEntry:
    """One change to one record (data-schema.md §3 `audit_entry`, FR-EDT-3, NFR-5).

    Append-only. `before_json` / `after_json` hold full snapshots of the record (DL-25).
    """

    id: str
    operation_group_id: str
    record_type: str
    record_id: str
    action: AuditAction
    before_json: dict[str, Any] | None = None
    after_json: dict[str, Any] | None = None
    actor: Actor
    mode: Mode
    trigger_type: TriggerType
    trigger_id: str | None = None
    at: datetime


@dataclass(frozen=True, kw_only=True)
class OperationGroup:
    """All changes of one command or bulk operation; the unit of undo (FR-EDT-6)."""

    id: str
    label: str | None = None
    actor: Actor
    mode: Mode
    summary_json: dict[str, Any] = field(default_factory=dict)
    undone_by: str | None = None
    at: datetime
