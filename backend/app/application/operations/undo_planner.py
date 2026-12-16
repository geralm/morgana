from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any

from app.application.operations.audited_writer import REPOSITORIES
from app.domain.models.audit import AuditEntry
from app.domain.models.classification import EquivalenceMember
from app.domain.models.document import Evidence
from app.domain.models.enums import AuditAction, Lifecycle, ReviewStatus
from app.domain.models.filter import Filter
from app.domain.models.movement import ItemTag, MovementTag
from app.ports.persistence import IUnitOfWork
from app.shared.dataclass_codec import DataclassCodec
from app.shared.result import ErrorDetail, ErrorType, Result

# DL-71: no lifecycle; undo removes the row, the audit keeps it. Tags too, since `classify` replaces tag sets.
# Rows without a lifecycle: undo removes the ones a group added and adds back the ones it removed (DL-71, DL-122).
_REMOVABLE: dict[str, type] = {"evidence": Evidence, "item_tag": ItemTag, "movement_tag": MovementTag,
                               "equivalence_member": EquivalenceMember}
_BOOKKEEPING = frozenset({"version", "updated_at", "card_version"})   # card_version only rises (DL-52, OPS-4)


@dataclass(frozen=True)
class RecordRestore:
    """One record to put back: `target` is the full record to write (`None` = nothing to do)."""

    record_type: str
    record_id: str
    current: Any
    target: Any              # None: remove the record (evidence, DL-71)
    action: AuditAction
    conflict: bool = False   # changed again after the group (DL-11)


@dataclass
class UndoPlan:
    restores: list[RecordRestore] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)   # created records with no lifecycle (tags)

    @property
    def conflicts(self) -> list[RecordRestore]:
        return [r for r in self.restores if r.conflict]


class UndoPlanner:
    """Works out what undoing a group, or reverting a record, must write (operations.md §6).

    Reads the audit history; writes nothing. Fails whole if any record or its
    history was permanently deleted (OPS-3).
    """

    def __init__(self, codec: DataclassCodec) -> None:
        self._codec = codec

    async def plan_group(self, uow: IUnitOfWork, group_id: str) -> Result[UndoPlan, ErrorDetail]:
        entries = await uow.audit.find(Filter.where(operation_group_id=group_id))
        if not entries.is_success:
            return entries.propagate()
        if not entries.value:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Operation not found."))
        by_record: dict[tuple[str, str], list[AuditEntry]] = {}
        for entry in entries.value:
            if self._purged(entry):
                return self._ops3()
            by_record.setdefault((entry.record_type, entry.record_id), []).append(entry)

        plan = UndoPlan()
        for (record_type, record_id), history in by_record.items():
            history.sort(key=self._order)
            first_before, last_after = history[0].before_json, history[-1].after_json
            current = await self._current(uow, record_type, record_id)
            if not current.is_success:
                return current.propagate()
            if current.value is None:
                if record_type in _REMOVABLE and first_before is not None and last_after is None:
                    target = self._codec.from_dict(_REMOVABLE[record_type], first_before)   # removed: add it back
                    if not target.is_success:
                        return target.propagate()
                    plan.restores.append(RecordRestore(record_type, record_id, None, target.value, AuditAction.RESTORE))
                    continue
                return self._ops3()
            if first_before is None:   # created by the group: retire it
                restore = self._retire(record_type, record_id, current.value)
                if restore is None:
                    plan.skipped.append(f"{record_type}:{record_id}")
                else:
                    # DL-108: a record changed after the group created it loses that change; the owner confirms first.
                    # Cards are left out: their versions move with the records they are about (DL-52), and undo
                    # never reopens them anyway (DL-73).
                    later = record_type != "review_item" and getattr(current.value, "version", None) not in (
                        None, (last_after or {}).get("version"))
                    plan.restores.append(dataclasses.replace(restore, conflict=later))
                continue
            changed = {k for k in first_before if k not in _BOOKKEEPING and first_before.get(k) != (last_after or {}).get(k)}
            if not changed:   # only bookkeeping changed (e.g. a card made outdated): nothing to undo
                continue
            conflict = getattr(current.value, "version", None) != (last_after or {}).get("version")
            target = await self._with_fields(current.value, first_before, changed)
            if not target.is_success:
                return target.propagate()
            final = self._never_reopen(record_type, current.value, target.value)
            plan.restores.append(RecordRestore(record_type, record_id, current.value, final,
                                               self._action(record_type, current.value, final), conflict))
        return Result.ok(plan)

    async def plan_revert(self, uow: IUnitOfWork, record_type: str, record_id: str,
                          to_version: int) -> Result[UndoPlan, ErrorDetail]:
        """FR-EDT-4: the record as it was at `to_version`, rebuilt from its audit snapshots."""
        if record_type not in REPOSITORIES:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", "Unknown record type."))
        history = await uow.audit.find(Filter.where(record_type=record_type, record_id=record_id))
        if not history.is_success:
            return history.propagate()
        if any(self._purged(e) for e in history.value):
            return self._ops3()
        snapshot = next((e.after_json for e in history.value
                         if e.after_json is not None and e.after_json.get("version") == to_version), None)
        if snapshot is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "That version does not exist."))
        current = await self._current(uow, record_type, record_id)
        if not current.is_success:
            return current.propagate()
        if current.value is None:
            return self._ops3()
        changed = {k for k in snapshot if k not in _BOOKKEEPING}
        target = await self._with_fields(current.value, snapshot, changed)
        if not target.is_success:
            return target.propagate()
        action = self._action(record_type, current.value, target.value)
        return Result.ok(UndoPlan(restores=[RecordRestore(record_type, record_id, current.value, target.value, action)]))

    # ---- helpers -------------------------------------------------------------------

    async def _current(self, uow: IUnitOfWork, record_type: str, record_id: str) -> Result[Any, ErrorDetail]:
        if record_type == "settings":
            return await uow.settings.get()
        repository = REPOSITORIES.get(record_type)
        if repository is None:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", "Unknown record type."))
        return await getattr(uow, repository).get(record_id)

    async def _with_fields(self, current: Any, source: dict[str, Any], fields: set[str]) -> Result[Any, ErrorDetail]:
        row = self._codec.to_dict(current)
        for name in fields:
            row[name] = source.get(name)
        return self._codec.from_dict(type(current), row)

    def _retire(self, record_type: str, record_id: str, current: Any) -> RecordRestore | None:
        if record_type == "review_item":
            target = dataclasses.replace(current, status=ReviewStatus.DISMISSED)
            return RecordRestore(record_type, record_id, current, target, AuditAction.UPDATE)
        if record_type in _REMOVABLE:
            return RecordRestore(record_type, record_id, current, None, AuditAction.SOFT_DELETE)
        if not hasattr(current, "lifecycle"):
            return None
        target = dataclasses.replace(current, lifecycle=Lifecycle.DELETED)
        return RecordRestore(record_type, record_id, current, target, self._action(record_type, current, target))

    @staticmethod
    def _never_reopen(record_type: str, current: Any, target: Any) -> Any:
        """DL-73: a card the group resolved is dismissed, not reopened, so an undone change is not offered again."""
        if record_type == "review_item" and target.status is ReviewStatus.OPEN and current.status is not ReviewStatus.OPEN:
            return dataclasses.replace(target, status=ReviewStatus.DISMISSED)
        return target

    @staticmethod
    def _action(record_type: str, current: Any, target: Any) -> AuditAction:
        before, after = getattr(current, "lifecycle", None), getattr(target, "lifecycle", None)
        if before == after:
            return AuditAction.UPDATE
        deleting = after is Lifecycle.DELETED
        if record_type == "link":
            return AuditAction.UNLINK if deleting else AuditAction.LINK
        return AuditAction.SOFT_DELETE if deleting else AuditAction.RESTORE

    @staticmethod
    def _order(entry: AuditEntry) -> tuple[int, int]:
        version = (entry.after_json or entry.before_json or {}).get("version", 0)
        return (0 if entry.before_json is None else 1, version if isinstance(version, int) else 0)

    @staticmethod
    def _purged(entry: AuditEntry) -> bool:
        return entry.action is AuditAction.PURGE or (entry.after_json or {}).get("purged") is True \
            or (entry.before_json or {}).get("purged") is True

    @staticmethod
    def _ops3() -> Result[Any, ErrorDetail]:
        return Result.fail(ErrorType.CONFLICT, ErrorDetail(
            "OPS-3", "This change cannot be undone: some of its data was permanently deleted."))
