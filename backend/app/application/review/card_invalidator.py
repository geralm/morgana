from __future__ import annotations

import dataclasses
from typing import Any

from app.application.operations.audited_writer import AuditedWriter
from app.domain.models.audit import AuditEntry
from app.domain.models.enums import Actor, ReviewStatus
from app.domain.models.filter import Filter
from app.ports.persistence import IUnitOfWork
from app.shared.result import ErrorDetail, Result


class CardInvalidator:
    """DL-52, FR-DSH-5, OPS-4: when a commit changes a record an open card is about, that card's
    `card_version` rises in the same commit, so a tap on the version the owner saw is refused.
    Cards written by this same operation (the one being resolved) are left alone."""

    async def bump(self, uow: IUnitOfWork, writer: AuditedWriter) -> Result[list[tuple[str, int]], ErrorDetail]:
        """Returns `(card id, new version)` for each card made outdated."""
        entries = [e for e in writer.entries if e.record_type != "review_item"]
        changed = {e.record_id for e in entries}
        written = {e.record_id for e in writer.entries if e.record_type == "review_item"}
        if not changed:
            return Result.ok([])
        found = await uow.review_items.find(Filter.where(status=ReviewStatus.OPEN))
        if not found.is_success:
            return found
        outdated: list[tuple[str, int]] = []
        for item in found.value:
            if item.id in written or not self._touches(item.subject_json, changed, entries):
                continue
            bumped = dataclasses.replace(item, card_version=item.card_version + 1)
            saved = await writer.update("review_items", item, bumped, actor=Actor.SYSTEM)   # DL-10
            if not saved.is_success:
                return saved
            outdated.append((item.id, bumped.card_version))
        return Result.ok(outdated)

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
