from __future__ import annotations

import dataclasses
from typing import Any

from app.application.operations.command_dispatcher import CommandDispatcher
from app.application.operations.commands.command_serializer import CommandSerializer
from app.application.operations.commands.review import (
    DecideReviewCommand,
    DecisionChoice,
    DismissReviewCommand,
    RecordReviewReminderCommand,
    ResolveBatchCommand,
    ResolveReviewCommand,
    ReviseDecisionCommand,
)
from app.application.operations.commands.undo import UndoGroupCommand
from app.application.operations.handler_context import HandlerContext
from app.application.review.classify_option import ClassifyOption
from app.domain.models.enums import ReviewKind, ReviewStatus
from app.domain.models.review import ReviewItem
from app.shared.result import ErrorDetail, ErrorType, Result

_OK: Result[None, ErrorDetail] = Result.ok(None)


class _Cards:
    """Loading and closing review items, shared by the three handlers."""

    @staticmethod
    async def open_item(hc: HandlerContext, review_item_id: str) -> Result[ReviewItem, ErrorDetail]:
        found = await hc.require("review_items", review_item_id)
        if not found.is_success:
            return found.propagate()
        item: ReviewItem = found.value
        if item.status is not ReviewStatus.OPEN:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                "not_open", "This card was already decided.", {"id": item.id, "status": item.status.value}))
        return Result.ok(item)

    @staticmethod
    def check_version(item: ReviewItem, card_version: int) -> Result[None, ErrorDetail]:
        """OPS-4: acting on an outdated card is refused; the caller shows the current version."""
        if card_version != item.card_version:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                "card_outdated", "This card changed. Here is the current version.",
                {"id": item.id, "current_version": item.card_version}))
        return _OK

    @staticmethod
    async def close(hc: HandlerContext, item: ReviewItem, status: ReviewStatus,
                    resolution: dict[str, Any] | None) -> Result[None, ErrorDetail]:
        now = hc.clock.now()
        closed = dataclasses.replace(item, status=status, resolution_json=resolution, resolved_at=now, updated_at=now)
        updated = await hc.writer.update("review_items", item, closed)
        return updated if not updated.is_success else _OK


class ResolveReviewHandler:
    """`resolve_review` (operations.md §3). The chosen option's operation runs inside this unit of work:
    - `apply_proposed`: the stored command, as an approved proposal, validated again (DL-9, DL-42);
    - `none`: nothing but the resolution (reject, keep as is);
    - a command (JSON): that command, as the owner's choice (candidate cards, Epics 4–6).
    """

    DECISIONS = {"approve": "approved", "reject": "rejected", "confirm": "kept", "keep_pending": "kept"}

    def __init__(self, dispatcher: CommandDispatcher, serializer: CommandSerializer) -> None:
        self._dispatcher = dispatcher
        self._serializer = serializer

    async def handle(self, command: ResolveReviewCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        loaded = await _Cards.open_item(hc, command.review_item_id)
        if not loaded.is_success:
            return loaded.propagate()
        item = loaded.value
        current = _Cards.check_version(item, command.card_version)
        if not current.is_success:
            return current.propagate()
        applied = await self.apply_option(item, command.option_id, hc)
        if not applied.is_success:
            return applied.propagate()
        resolution = {"option_id": command.option_id,
                      "decision": self.DECISIONS.get(command.option_id, "chosen")}
        return await _Cards.close(hc, item, ReviewStatus.RESOLVED, resolution)

    async def apply_option(self, item: ReviewItem, option_id: str, hc: HandlerContext) -> Result[None, ErrorDetail]:
        """Runs the operation of one option of the card, inside the caller's unit of work."""
        option = next((c for c in item.candidates_json if c.get("id") == option_id), None)
        other = ClassifyOption.chosen(option_id) if item.kind is ReviewKind.CLASSIFICATION else None
        if option is None and other is not None:   # DL-76: any other category; classify checks it (INV-7)
            option = {"id": option_id, "operation": ClassifyOption.command(item.subject_json, other)}
        if option is None:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", "This card has no such option.", {"option_id": option_id}))
        return await self.apply(item, option.get("operation", "none"), hc)

    async def apply(self, item: ReviewItem, operation: Any, hc: HandlerContext) -> Result[None, ErrorDetail]:
        """Runs an option's operation (`none`, `apply_proposed` or a command as JSON) in the caller's unit of work."""
        if operation == "none":
            return _OK
        if operation == "apply_proposed":
            if item.proposed_operation_json is None:
                return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail("unexpected", "The card has no stored change."))
            stored = self._serializer.from_json(item.proposed_operation_json)
            approved, hc.approved_proposal = hc.approved_proposal, True
            try:
                return await self._run(stored, hc)
            finally:
                hc.approved_proposal = approved
        if isinstance(operation, dict):
            return await self._run(self._serializer.from_json(operation), hc)
        return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail("unexpected", "Unknown option operation."))

    async def _run(self, stored: Result[Any, ErrorDetail], hc: HandlerContext) -> Result[None, ErrorDetail]:
        if not stored.is_success:
            return stored.propagate()
        return await self._dispatcher.run(stored.value, hc)


class DecideReviewHandler:
    """`decide_review` (DL-101): the agent's choice on an open card it may settle in Automatic Mode. The option runs
    as the agent, so the records it writes are marked `decided_by=agent`; the card closes with that resolution."""

    DECIDABLE = (ReviewKind.UNCERTAIN_MATCH, ReviewKind.AMBIGUOUS_REFERENCE, ReviewKind.CLASSIFICATION)
    _HINTED = ("hint", "merchant_hint")

    def __init__(self, resolve: ResolveReviewHandler) -> None:
        self._resolve = resolve

    async def handle(self, command: DecideReviewCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        for choice in command.choices:
            decided = await self._decide(choice, hc)
            if not decided.is_success:
                return decided.propagate()
        return _OK

    async def _decide(self, choice: DecisionChoice, hc: HandlerContext) -> Result[None, ErrorDetail]:
        loaded = await _Cards.open_item(hc, choice.review_item_id)
        if not loaded.is_success:
            return loaded.propagate()
        item = loaded.value
        if item.kind not in self.DECIDABLE:   # DL-107: unclear types and proposals stay with the owner
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "not_decidable", "The agent cannot settle this card.", {"kind": item.kind.value}))
        if item.kind is ReviewKind.CLASSIFICATION:
            applied = await self._classify(item, choice.option_id, hc)
        else:
            applied = await self._resolve.apply_option(item, choice.option_id, hc)
        if not applied.is_success:
            return applied.propagate()
        resolution = {"option_id": choice.option_id, "decision": "chosen", "decided_by": "agent",
                      "group_id": hc.writer.group_id}   # the decision's group: Undo and Review use it
        return await _Cards.close(hc, item, ReviewStatus.RESOLVED, resolution)

    async def _classify(self, item: ReviewItem, option_id: str, hc: HandlerContext) -> Result[None, ErrorDetail]:
        """FR-CLS-7: the pre-selected suggestion, as the agent's: `hint` when it came from a hint (exact product text,
        or the shop for a movement without products), `agent_judgment` otherwise. Never a user confirmation, so no
        hint learns from it (FR-CLS-4)."""
        subject = item.subject_json
        category_id = subject.get("suggested_category_id")
        if option_id != "suggested" or not category_id:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", "The agent only applies the suggested category.", {"option_id": option_id}))
        source = "hint" if subject.get("suggestion") in self._HINTED else "agent_judgment"
        return await self._resolve.apply(item, {"command": "classify", "classifications": [{
            "record_type": subject.get("record_type"), "record_id": subject.get("record_id"),
            "category_id": category_id, "tag_ids": None, "source": source}]}, hc)


class ReviseDecisionHandler:
    """`revise_decision` (DL-101): the owner picks another option on a card the agent decided."""

    def __init__(self, resolve: ResolveReviewHandler, dispatcher: CommandDispatcher) -> None:
        self._resolve = resolve
        self._dispatcher = dispatcher

    async def handle(self, command: ReviseDecisionCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        found = await hc.require("review_items", command.review_item_id)
        if not found.is_success:
            return found.propagate()
        item: ReviewItem = found.value
        decided = item.resolution_json or {}
        if item.status is not ReviewStatus.RESOLVED or decided.get("decided_by") != "agent":
            return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                "not_agent_decision", "Only a decision the agent made can be reviewed this way.",
                {"id": item.id, "status": item.status.value}))
        current = _Cards.check_version(item, command.card_version)
        if not current.is_success:
            return current.propagate()
        if command.option_id == decided.get("option_id"):
            return _OK   # the owner keeps the agent's choice
        if item.kind is not ReviewKind.CLASSIFICATION:
            # A match or a reference: the agent's change is reverted exactly, then the owner's option applies.
            undone = await self._dispatcher.run(UndoGroupCommand(group_id=str(decided.get("group_id")),
                                                                 confirm_overwrite=command.confirm_overwrite), hc)
            if not undone.is_success:
                return undone.propagate()
            reloaded = await hc.require("review_items", item.id)
            if not reloaded.is_success:
                return reloaded.propagate()
            item = reloaded.value
        elif command.option_id == "skip":
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", "To remove the agent's categories, undo the decision.", {"option_id": "skip"}))
        applied = await self._resolve.apply_option(item, command.option_id, hc)
        if not applied.is_success:
            return applied.propagate()
        resolution = {"option_id": command.option_id, "decision": "chosen", "decided_by": "user",
                      "revised_from": decided.get("option_id")}
        return await _Cards.close(hc, item, ReviewStatus.RESOLVED, resolution)


class DismissReviewHandler:
    async def handle(self, command: DismissReviewCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        loaded = await _Cards.open_item(hc, command.review_item_id)
        if not loaded.is_success:
            return loaded.propagate()
        return await _Cards.close(hc, loaded.value, ReviewStatus.DISMISSED, {"decision": "dismissed"})


class ResolveBatchHandler:
    """FR-REV-6: classification cards only. Every card is checked before any is resolved, so a batch
    with one other kind, or one outdated card, changes nothing."""

    MAX = 200

    def __init__(self, single: ResolveReviewHandler) -> None:
        self._single = single

    async def handle(self, command: ResolveBatchCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        if not command.choices or len(command.choices) > self.MAX:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", f"Choose 1 to {self.MAX} cards."))
        refused: list[str] = []
        for choice in command.choices:
            loaded = await _Cards.open_item(hc, choice.review_item_id)
            if not loaded.is_success:
                return loaded.propagate()
            if loaded.value.kind is not ReviewKind.CLASSIFICATION or not loaded.value.batchable:
                refused.append(choice.review_item_id)
                continue
            current = _Cards.check_version(loaded.value, choice.card_version)
            if not current.is_success:
                return current.propagate()
        if refused:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "batch_not_allowed", "Only classification suggestions can be confirmed together.",
                {"ids": refused}))
        for choice in command.choices:
            done = await self._single.handle(ResolveReviewCommand(
                review_item_id=choice.review_item_id, card_version=choice.card_version,
                option_id=choice.option_id), hc)
            if not done.is_success:
                return done.propagate()
        return _OK


class RecordReviewReminderHandler:
    async def handle(self, command: RecordReviewReminderCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        if hc.settings is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "The instance is not initialized."))
        saved = await hc.writer.save_settings(hc.settings, dataclasses.replace(
            hc.settings, last_review_reminder_at=hc.clock.now()))
        return saved if not saved.is_success else _OK
