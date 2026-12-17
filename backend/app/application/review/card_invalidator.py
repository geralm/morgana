from __future__ import annotations

import dataclasses
from typing import Any

from app.application.operations.audited_writer import AuditedWriter
from app.domain.models.audit import AuditEntry
from app.domain.models.enums import Actor, ReviewKind, ReviewStatus
from app.domain.models.filter import Filter
from app.domain.models.review import ReviewItem
from app.domain.rules.pending_fields import PendingFields
from app.ports.persistence import IUnitOfWork
from app.shared.clock import Clock
from app.shared.result import ErrorDetail, Result


class CardInvalidator:
    """DL-52, FR-DSH-5, OPS-4: when a commit changes a record an open card is about, that card's
    `card_version` rises in the same commit, so a tap on the version the owner saw is refused.
    Cards written by this same operation (the one being resolved) are left alone."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._fields = PendingFields()

    async def bump(self, uow: IUnitOfWork, writer: AuditedWriter) -> Result[list[tuple[str, int]], ErrorDetail]:
        """Returns `(card id, new version)` for each card made outdated."""
        entries = [e for e in writer.entries if e.record_type != "review_item"]
        changed = {e.record_id for e in entries}
        written = {e.record_id for e in writer.entries if e.record_type == "review_item"}
        if not changed:
            return Result.ok([])
        found = await uow.review_items.find(Filter.where(status=ReviewStatus.OPEN))
        if not found.is_success:
            return found.propagate()
        outdated: list[tuple[str, int]] = []
        for item in found.value:
            if item.id in written or not self._touches(item.subject_json, changed, entries):
                continue
            bumped = dataclasses.replace(item, card_version=item.card_version + 1)
            if item.kind is ReviewKind.PENDING_FIELD:
                bumped = self._without_given(bumped, entries)
            saved = await writer.update("review_items", item, bumped, actor=Actor.SYSTEM)   # DL-10
            if not saved.is_success:
                return saved.propagate()
            outdated.append((item.id, bumped.card_version))
        return Result.ok(outdated)

    def _without_given(self, item: ReviewItem, entries: list[AuditEntry]) -> ReviewItem:
        """DL-124: a "values could not be read" card lists only the values still unread; once the owner has given
        them all (here, in the other interface) it closes as resolved by the owner."""
        latest: dict[str, dict[str, Any]] = {}
        for e in entries:
            if e.after_json is not None:
                latest[e.record_id] = e.after_json
        movement_id = str(item.subject_json.get("movement_id") or "")
        fields = item.subject_json.get("fields") or []
        left = [f for f in fields if not self._given(f, latest.get(str(f.get("item_id") or movement_id)))]
        if len(left) == len(fields):
            return item
        changed = dataclasses.replace(item, subject_json={**item.subject_json, "fields": left})
        if left:
            return changed
        now = self._clock.now()
        return dataclasses.replace(changed, status=ReviewStatus.RESOLVED, resolved_at=now, updated_at=now,
                                   resolution_json={"decision": "values_given", "decided_by": "user"})

    def _given(self, field: Any, record: dict[str, Any] | None) -> bool:
        """The field's value now has a status other than pending (FR-EXT-4: given by the owner, or confirmed)."""
        if not isinstance(field, dict) or record is None:
            return False
        name = self._fields.status_field(str(field.get("field")), field.get("item_id") is not None)
        status = record.get(name) if name else None
        return status is not None and status != "pending"

    @staticmethod
    def _touches(subject: dict[str, Any], changed: set[str], entries: list[AuditEntry]) -> bool:
        """A card is about its `record_ids`, and, for a "values could not be read" card (FR-EXT-4), about the unread
        value of each product line it lists: editing that value in the other interface outdates it (FR-DSH-5), while
        another change to the line (its category, say) does not."""
        if changed.intersection(str(i) for i in subject.get("record_ids") or []):
            return True
        wanted = {(str(f["item_id"]), str(f.get("field", ""))) for f in subject.get("fields") or []
                  if isinstance(f, dict) and f.get("item_id")}
        for e in entries:
            before, after = e.before_json or {}, e.after_json or {}
            keys = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
            if any(item_id == e.record_id and any(k.startswith(field) for k in keys) for item_id, field in wanted):
                return True
        return False
