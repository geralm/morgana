from __future__ import annotations

import dataclasses
from typing import Any

from app.application.operations.context import ImpactSummary
from app.domain.models.audit import AuditEntry
from app.domain.models.enums import Actor, AuditAction, DecidedBy, Lifecycle, Mode, TriggerType, ValueStatus
from app.domain.models.settings import Settings
from app.ports.persistence import IUnitOfWork
from app.shared.clock import Clock
from app.shared.dataclass_codec import DataclassCodec
from app.shared.id_generator import IdGenerator
from app.shared.result import ErrorDetail, Result

# Unit-of-work repository → record type written in audit entries (data-schema.md table names).
RECORD_TYPES: dict[str, str] = {
    "accounts": "account", "categories": "category", "documents": "document", "evidence": "evidence",
    "movements": "movement", "items": "item", "receipt_discounts": "receipt_discount", "links": "link",
    "item_tags": "item_tag", "movement_tags": "movement_tag", "equivalences": "equivalence_group",
    "equivalence_members": "equivalence_member", "hints": "hint", "review_items": "review_item",
    "unprocessed": "unprocessed_item", "plans": "plan", "messages": "conversation_message",
}
REPOSITORIES: dict[str, str] = {v: k for k, v in RECORD_TYPES.items()}

_COUNTED_AMOUNT = {ValueStatus.CONFIRMED.value, ValueStatus.USER_PROVIDED.value}


class AuditedWriter:
    """Every write of one operation group, each with its audit entry (FR-EDT-3, NFR-5, rule 6).

    Bumps `version` and `updated_at`, stores full before/after snapshots (DL-25),
    and builds the FR-EDT-6 impact summary with the links removed (FR-EDT-5, DL-20).
    """

    def __init__(
        self, uow: IUnitOfWork, codec: DataclassCodec, clock: Clock, ids: IdGenerator,
        group_id: str, actor: Actor, mode: Mode, trigger_type: TriggerType, trigger_id: str | None,
    ) -> None:
        self._uow = uow
        self._codec = codec
        self._clock = clock
        self._ids = ids
        self.group_id = group_id
        self._actor = actor
        self._mode = mode
        self._trigger_type = trigger_type
        self._trigger_id = trigger_id
        self.entries: list[AuditEntry] = []

    # ---- writes -----------------------------------------------------------------

    async def add(self, repository: str, entity: Any, action: AuditAction = AuditAction.CREATE,
                  actor: Actor | None = None) -> Result[Any, ErrorDetail]:
        saved = await getattr(self._uow, repository).add(entity)
        if not saved.is_success:
            return saved.propagate()
        return await self._audit(RECORD_TYPES[repository], entity.id, action, None, entity, actor)

    async def update(self, repository: str, before: Any, after: Any,
                     action: AuditAction = AuditAction.UPDATE, actor: Actor | None = None) -> Result[Any, ErrorDetail]:
        changes: dict[str, Any] = {}
        if hasattr(after, "version"):
            changes["version"] = before.version + 1
        if hasattr(after, "updated_at"):
            changes["updated_at"] = self._clock.now()
        after = dataclasses.replace(after, **changes)
        saved = await getattr(self._uow, repository).update(after)
        if not saved.is_success:
            return saved.propagate()
        return await self._audit(RECORD_TYPES[repository], after.id, action, before, after, actor)

    async def remove(self, repository: str, entity: Any) -> Result[Any, ErrorDetail]:
        """DL-71: an evidence row added by an undone group is removed; the audit keeps it whole (after = empty),
        so undoing the undo adds it back."""
        removed = await getattr(self._uow, repository).remove(entity.id)
        if not removed.is_success:
            return removed.propagate()
        return await self._audit(RECORD_TYPES[repository], entity.id, AuditAction.SOFT_DELETE, entity, None, None)

    async def set_lifecycle(self, repository: str, entity: Any, lifecycle: Lifecycle,
                            action: AuditAction) -> Result[Any, ErrorDetail]:
        """Soft delete / restore (FR-EDT-2), link / unlink."""
        return await self.update(repository, entity, dataclasses.replace(entity, lifecycle=lifecycle), action)

    async def save_settings(self, before: Settings | None, after: Settings) -> Result[Any, ErrorDetail]:
        saved = await self._uow.settings.save(after)
        if not saved.is_success:
            return saved.propagate()
        action = AuditAction.CREATE if before is None else AuditAction.UPDATE
        return await self._audit("settings", "settings", action, before, after, None)

    # ---- summary ----------------------------------------------------------------

    def summary(self) -> ImpactSummary:
        """DL-20: affected movements, their counted amounts, pending, user-reviewed, links removed."""
        latest: dict[str, dict[str, Any]] = {}
        for entry in self.entries:
            if entry.record_type == "movement" and entry.after_json is not None:
                latest[entry.record_id] = entry.after_json
        total = pending = reviewed = 0
        for movement in latest.values():
            if movement.get("amount_status") in _COUNTED_AMOUNT and movement.get("amount_minor") is not None:
                total += movement["amount_minor"]
            elif movement.get("amount_status") == ValueStatus.PENDING.value:
                pending += 1
            if (movement.get("decided_by") == DecidedBy.USER.value
                    or ValueStatus.USER_PROVIDED.value in (movement.get("type_status"), movement.get("amount_status"))):
                reviewed += 1
        removed = tuple(e.record_id for e in self.entries if e.action is AuditAction.UNLINK)
        return ImpactSummary(len(latest), total, pending, reviewed, len(removed), removed)

    def created_ids(self) -> tuple[str, ...]:
        return tuple(e.record_id for e in self.entries if e.action in (AuditAction.CREATE, AuditAction.LINK))

    def updated_ids(self) -> tuple[str, ...]:
        created = set(self.created_ids())
        return tuple(dict.fromkeys(e.record_id for e in self.entries if e.record_id not in created))

    # ---- internals --------------------------------------------------------------

    async def _audit(self, record_type: str, record_id: str, action: AuditAction,
                     before: Any, after: Any, actor: Actor | None) -> Result[Any, ErrorDetail]:
        entry = AuditEntry(
            id=self._ids.new_id(), operation_group_id=self.group_id, record_type=record_type,
            record_id=record_id, action=action,
            before_json=None if before is None else self._codec.to_dict(before),
            after_json=None if after is None else self._codec.to_dict(after),
            actor=actor or self._actor, mode=self._mode, trigger_type=self._trigger_type,
            trigger_id=self._trigger_id, at=self._clock.now(),
        )
        appended = await self._uow.audit.append(entry)
        if not appended.is_success:
            return appended.propagate()
        self.entries.append(entry)
        return Result.ok(after)
