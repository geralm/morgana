from __future__ import annotations

from typing import Any

from app.application.operations.commands.proposals import ApproveProposalCommand, RejectProposalCommand
from app.application.operations.context import Context, OperationResult
from app.application.operations.operations_service import OperationsService
from app.domain.models.enums import Actor, ReviewKind, ReviewStatus, TriggerType
from app.domain.models.filter import Filter
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.result import ErrorDetail, Result

_PROPOSALS = (ReviewKind.PROPOSED_CHANGE, ReviewKind.ACCOUNT_PROPOSAL, ReviewKind.CATEGORY_PROPOSAL)


class ProposalQueue:
    """Open agent proposals and the owner's approve/reject, until review cards arrive in Epic 3 (DL-42)."""

    def __init__(self, units: IUnitOfWorkFactory, operations: OperationsService) -> None:
        self._units = units
        self._operations = operations

    async def open(self) -> Result[list[dict[str, Any]], ErrorDetail]:
        async with self._units.read() as uow:
            found = await uow.review_items.find(Filter.where(status=ReviewStatus.OPEN), order_by=["created_at"])
        if not found.is_success:
            return found
        return Result.ok([{"id": i.id, "kind": i.kind.value, "operation": i.proposed_operation_json,
                           "message_id": i.message_id, "created_at": i.created_at}
                          for i in found.value if i.kind in _PROPOSALS])

    async def approve(self, review_item_id: str) -> Result[OperationResult, ErrorDetail]:
        return await self._operations.execute(ApproveProposalCommand(review_item_id=review_item_id),
                                              Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD))

    async def reject(self, review_item_id: str) -> Result[OperationResult, ErrorDetail]:
        return await self._operations.execute(RejectProposalCommand(review_item_id=review_item_id),
                                              Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD))
