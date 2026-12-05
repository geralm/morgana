from __future__ import annotations

from typing import Any

from app.application.review.review_subjects import ReviewSubjects
from app.domain.models.enums import ReviewKind
from app.domain.models.review import ReviewItem
from app.domain.rules.movement_validator import FollowUp
from app.shared.clock import Clock
from app.shared.id_generator import IdGenerator

_APPROVE_OPTIONS: list[dict[str, Any]] = [
    {"id": "approve", "label": "Approve", "operation": "apply_proposed"},
    {"id": "reject", "label": "Reject", "operation": "none"},
]


class ReviewItemFactory:
    """Builds the review items the operations layer opens (operations.md §2, DL-6, DL-8, VAL-4).

    `subject_json.record_ids` lists the records the item is about (DL-52).
    """

    def __init__(self, clock: Clock, ids: IdGenerator) -> None:
        self._clock = clock
        self._ids = ids
        self._subjects = ReviewSubjects()

    def proposal(self, kind: ReviewKind, command_json: dict[str, Any], data_version: int,
                 trigger_id: str | None, reason: str | None = None) -> ReviewItem:
        """A command waiting for the owner's approval: `proposed_change`, `account_proposal`, `category_proposal`."""
        subject: dict[str, Any] = {"command": command_json.get("command"),
                                   "record_ids": self._subjects.of_command(command_json)}
        if reason is not None:
            subject["reason"] = reason
        return self._item(kind, subject, list(_APPROVE_OPTIONS), command_json, data_version, trigger_id)

    def follow_up(self, follow_up: FollowUp, data_version: int, trigger_id: str | None) -> ReviewItem:
        """`date_check` (VAL-3, DL-6), `total_mismatch` (VAL-4) or `pending_field` (FR-EXT-4, DL-62)."""
        options = ([{"id": "keep_pending", "label": "Keep pending", "operation": "none"}]
                   if follow_up.kind is ReviewKind.PENDING_FIELD else
                   [{"id": "confirm", "label": "Keep as is", "operation": "none"}])
        subject = {**follow_up.subject, "rule": follow_up.rule,
                   "record_ids": self._subjects.of_follow_up(follow_up.subject)}
        return self._item(follow_up.kind, subject, options, None,
                          data_version, trigger_id)

    def _item(self, kind: ReviewKind, subject: dict[str, Any], candidates: list[dict[str, Any]],
              command_json: dict[str, Any] | None, data_version: int, trigger_id: str | None) -> ReviewItem:
        now = self._clock.now()
        return ReviewItem(
            id=self._ids.new_id(), kind=kind, subject_json=subject, candidates_json=candidates,
            proposed_operation_json=command_json, batchable=kind is ReviewKind.CLASSIFICATION,
            data_version=data_version, message_id=trigger_id, created_at=now, updated_at=now,
        )
