from __future__ import annotations

import dataclasses

from app.application.operations.command_dispatcher import CommandDispatcher
from app.application.operations.commands.command_serializer import CommandSerializer
from app.application.operations.commands.proposals import ApproveProposalCommand, RejectProposalCommand
from app.application.operations.handler_context import HandlerContext
from app.domain.models.enums import ReviewKind, ReviewStatus
from app.domain.models.review import ReviewItem
from app.shared.result import ErrorDetail, ErrorType, Result

_PROPOSALS = (ReviewKind.PROPOSED_CHANGE, ReviewKind.ACCOUNT_PROPOSAL, ReviewKind.CATEGORY_PROPOSAL)


class _OpenProposal:
    @staticmethod
    async def load(hc: HandlerContext, review_item_id: str) -> Result[ReviewItem, ErrorDetail]:
        found = await hc.require("review_items", review_item_id)
        if not found.is_success:
            return found
        item: ReviewItem = found.value
        if item.kind not in _PROPOSALS or item.proposed_operation_json is None:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", "This is not a proposal."))
        if item.status is not ReviewStatus.OPEN:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("not_open", "This proposal was already decided."))
        return Result.ok(item)

    @staticmethod
    async def close(hc: HandlerContext, item: ReviewItem, status: ReviewStatus,
                    decision: str) -> Result[None, ErrorDetail]:
        now = hc.clock.now()
        closed = dataclasses.replace(item, status=status, resolution_json={"decision": decision},
                                     resolved_at=now)
        updated = await hc.writer.update("review_items", item, closed)
        return updated if not updated.is_success else Result.ok(None)


class ApproveProposalHandler:
    """DL-42: the stored command runs now, validated against current data, as an approved proposal
    (accounts get `created_by=approved_proposal`, movements keep `decided_by=agent`)."""

    def __init__(self, dispatcher: CommandDispatcher, serializer: CommandSerializer) -> None:
        self._dispatcher = dispatcher
        self._serializer = serializer

    async def handle(self, command: ApproveProposalCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        item = await _OpenProposal.load(hc, command.review_item_id)
        if not item.is_success:
            return item
        stored = self._serializer.from_json(item.value.proposed_operation_json or {})
        if not stored.is_success:
            return stored
        hc.approved_proposal = True
        done = await self._dispatcher.run(stored.value, hc)
        hc.approved_proposal = False
        if not done.is_success:
            return done
        return await _OpenProposal.close(hc, item.value, ReviewStatus.RESOLVED, "approved")


class RejectProposalHandler:
    async def handle(self, command: RejectProposalCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        item = await _OpenProposal.load(hc, command.review_item_id)
        if not item.is_success:
            return item
        return await _OpenProposal.close(hc, item.value, ReviewStatus.DISMISSED, "rejected")
