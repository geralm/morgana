from __future__ import annotations

from typing import Any

from app.application.review.classify_option import ClassifyOption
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
        """`date_check` (VAL-3, DL-6), `total_mismatch` (VAL-4), `pending_field` (FR-EXT-4, DL-62) or
        `foreign_currency` (FR-EXT-7)."""
        if follow_up.kind is ReviewKind.PROPOSED_CHANGE:   # VAL-2 over the limit: the link waits for the owner
            command = follow_up.subject["command"]
            subject = {k: v for k, v in follow_up.subject.items() if k != "command"}
            subject["record_ids"] = self._subjects.of_command(command)
            return self._item(ReviewKind.PROPOSED_CHANGE, {**subject, "command": command.get("command")},
                              list(_APPROVE_OPTIONS), command, data_version, trigger_id)
        if follow_up.kind is ReviewKind.FOREIGN_CURRENCY:
            options = self._currency_options(follow_up.subject)
        elif follow_up.kind is ReviewKind.CLASSIFICATION:
            options = self.classification_options(follow_up.subject)
        elif follow_up.kind is ReviewKind.PENDING_FIELD:
            options = [{"id": "keep_pending", "label": "Keep pending", "operation": "none"}]
            sent_on = next((f["sent_on"] for f in follow_up.subject.get("fields", []) if f.get("sent_on")), None)
            if sent_on:   # DL-161: one tap gives the undated photo the day it was sent, as the owner's value
                options.insert(0, {"id": "use_sent_day", "label": "Use the day it was sent", "date": sent_on,
                                   "operation": {"command": "edit_fields", "record_type": "movement",
                                                 "record_id": follow_up.subject["movement_id"],
                                                 "changes": {"date": sent_on}}})
        elif follow_up.kind in (ReviewKind.VALUE_DIFFERENCE, ReviewKind.PRODUCT_DIFFERENCE):
            options = self._difference_options(follow_up.subject)
        else:
            options = [{"id": "confirm", "label": "Keep as is", "operation": "none"}]
        subject = {**{k: v for k, v in follow_up.subject.items() if k != "replacement"}, "rule": follow_up.rule,
                   "record_ids": self._subjects.of_follow_up(follow_up.subject)}
        return self._item(follow_up.kind, subject, options, None,
                          data_version, trigger_id)

    def uncertain_match(self, incoming: dict[str, Any], candidate_ids: list[str], options: list[dict[str, Any]],
                        data_version: int, trigger_id: str | None) -> ReviewItem:
        """FR-DUP-4: the same purchase as one of these movements, or a separate one (rule 5). `incoming` is
        the new movement as a command would register it (masked); each option holds its own command."""
        subject = {"incoming": incoming, "candidate_ids": candidate_ids, "rule": "FR-DUP-4",
                   "record_ids": list(candidate_ids)}
        return self._item(ReviewKind.UNCERTAIN_MATCH, subject, options, None, data_version, trigger_id)

    def ambiguous_reference(self, incoming: dict[str, Any], candidate_ids: list[str], options: list[dict[str, Any]],
                            data_version: int, trigger_id: str | None) -> ReviewItem:
        """FR-MOV-3: a new refund or reimbursement that may belong to several expenses; each option registers
        it linked to one of them, or unlinked ("none of these")."""
        subject = {"incoming": incoming, "candidate_ids": candidate_ids, "rule": "FR-MOV-3",
                   "record_ids": list(candidate_ids)}
        return self._item(ReviewKind.AMBIGUOUS_REFERENCE, subject, options, None, data_version, trigger_id)

    def unclear_type(self, incoming: dict[str, Any], options: list[dict[str, Any]], data_version: int,
                     trigger_id: str | None) -> ReviewItem:
        """FR-EXT-5, DL-94: a fragment whose type is unclear ("twenty… yesterday"). Each option registers it with
        that type; refunds, reimbursements and transfers are answered in words. Nothing is registered before."""
        subject = {"incoming": incoming, "rule": "FR-EXT-5", "record_ids": []}
        return self._item(ReviewKind.UNCLEAR_TYPE, subject, options, None, data_version, trigger_id)

    @staticmethod
    def classification_options(subject: dict[str, Any]) -> list[dict[str, Any]]:
        """FR-REV-6, DL-76: confirm the pre-selected suggestion, or leave it unclassified. Any other active
        category is chosen with the option id `category:<id>` (ResolveReviewHandler)."""
        options: list[dict[str, Any]] = []
        suggested = subject.get("suggested_category_id")
        if suggested:
            options.append({"id": "suggested", "label": "", "category_id": suggested,
                            "operation": ClassifyOption.command(subject, suggested)})
        options.append({"id": "skip", "label": "Leave unclassified", "operation": "none"})
        return options

    @staticmethod
    def _difference_options(subject: dict[str, Any]) -> list[dict[str, Any]]:
        """DL-159: keep what is stored, or take what the new input read (an owner's edit, undoable)."""
        if "replacement" in subject:
            return [{"id": "keep_products", "label": "Keep the stored products", "operation": "none"},
                    {"id": "replace_products", "label": "Replace them with this document's",
                     "operation": subject["replacement"]}]
        changes = {f["field"]: f["new"] for f in subject.get("fields", [])}
        return [{"id": "keep_stored", "label": "Keep the stored values", "operation": "none"},
                {"id": "use_new", "label": "Use the new values", "operation": {
                    "command": "edit_fields", "record_type": "movement", "record_id": subject["movement_id"],
                    "changes": changes}}]

    @staticmethod
    def _currency_options(subject: dict[str, Any]) -> list[dict[str, Any]]:
        """FR-EXT-7: convert (amount pending until the owner gives it), drop, or keep the number as is."""
        movement_id = subject["movement_id"]

        def edit(changes: dict[str, Any]) -> dict[str, Any]:
            return {"command": "edit_fields", "record_type": "movement", "record_id": movement_id, "changes": changes}

        options = [{"id": "convert", "label": "Convert", "operation": edit({"currency_choice": "convert"})},
                   {"id": "drop", "label": "Don't register it",
                    "operation": {"command": "soft_delete", "movement_ids": [movement_id]}}]
        if subject.get("as_is_minor"):
            options.append({"id": "keep", "label": "Keep the number as is", "operation": edit(
                {"currency_choice": "keep", "amount_minor": subject["as_is_minor"]})})
        return options

    def plan_step_invalidated(self, command_json: dict[str, Any], plan_id: str, step_id: str, description: str,
                              changed_ids: list[str], data_version: int, trigger_id: str | None) -> ReviewItem:
        """FR-MOD-3, DL-111: a plan step whose records changed since the plan; it holds the step's exact command."""
        subject = {"plan_id": plan_id, "step_id": step_id, "description": description, "changed_ids": changed_ids,
                   "command": command_json.get("command"), "record_ids": self._subjects.of_command(command_json)}
        options = [{"id": "run", "label": "Run as planned", "operation": "apply_proposed"},
                   {"id": "leave", "label": "Leave it", "operation": "none"}]
        return self._item(ReviewKind.PLAN_STEP_INVALIDATED, subject, options, command_json, data_version, trigger_id)

    def _item(self, kind: ReviewKind, subject: dict[str, Any], candidates: list[dict[str, Any]],
              command_json: dict[str, Any] | None, data_version: int, trigger_id: str | None) -> ReviewItem:
        now = self._clock.now()
        return ReviewItem(
            id=self._ids.new_id(), kind=kind, subject_json=subject, candidates_json=candidates,
            proposed_operation_json=command_json, batchable=kind is ReviewKind.CLASSIFICATION,
            data_version=data_version, message_id=trigger_id, created_at=now, updated_at=now,
        )
