"""Undo commands (operations.md §3, §6; FR-EDT-4, OPS-3, DL-11)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from app.application.operations.command_policy import CommandPolicy


@dataclass(frozen=True, kw_only=True)
class UndoGroupCommand:
    """Reverts every change of an operation group in a new group (AC-6).

    If a record was changed again after the group, the owner must preview first and
    then confirm with `confirm_overwrite`; an agent's undo becomes a proposal (DL-11).
    """

    name: ClassVar[str] = "undo_group"
    policy: ClassVar[CommandPolicy] = CommandPolicy(proposes_on=frozenset({"undo_conflicts"}))
    group_id: str
    preview: bool = False
    confirm_overwrite: bool = False


@dataclass(frozen=True, kw_only=True)
class RevertRecordCommand:
    """Returns one record to a chosen earlier version; `preview=True` writes nothing (FR-EDT-4)."""

    name: ClassVar[str] = "revert_record"
    record_type: str      # e.g. "movement", "item", "link", "account"
    record_id: str
    to_version: int
    preview: bool = False
