from __future__ import annotations

import dataclasses

from app.application.operations.audited_writer import AuditedWriter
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
        changed = {e.record_id for e in writer.entries if e.record_type != "review_item"}
        written = {e.record_id for e in writer.entries if e.record_type == "review_item"}
        if not changed:
            return Result.ok([])
        found = await uow.review_items.find(Filter.where(status=ReviewStatus.OPEN))
        if not found.is_success:
            return found
        outdated: list[tuple[str, int]] = []
        for item in found.value:
            if item.id in written or not changed.intersection(item.subject_json.get("record_ids", [])):
                continue
            bumped = dataclasses.replace(item, card_version=item.card_version + 1)
            saved = await writer.update("review_items", item, bumped, actor=Actor.SYSTEM)   # DL-10
            if not saved.is_success:
                return saved
            outdated.append((item.id, bumped.card_version))
        return Result.ok(outdated)
