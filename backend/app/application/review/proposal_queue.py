from __future__ import annotations

from typing import Any

from app.application.operations.commands.review import ResolveReviewCommand
from app.application.operations.context import Context, OperationResult
from app.application.operations.operations_service import OperationsService
from app.domain.models.enums import Actor, ReviewKind, ReviewStatus, TriggerType
from app.domain.models.filter import Filter
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.result import ErrorDetail, ErrorType, Result

_PROPOSALS = (ReviewKind.PROPOSED_CHANGE, ReviewKind.ACCOUNT_PROPOSAL, ReviewKind.CATEGORY_PROPOSAL)


class ProposalQueue:
    """Temporary Settings → Debug list (DL-42); removed in Epic 3 step 9. Decides through `resolve_review`."""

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
        return await self._decide(review_item_id, "approve")

    async def reject(self, review_item_id: str) -> Result[OperationResult, ErrorDetail]:
        return await self._decide(review_item_id, "reject")

    async def _decide(self, review_item_id: str, option_id: str) -> Result[OperationResult, ErrorDetail]:
        async with self._units.read() as uow:
            item = await uow.review_items.get(review_item_id)
        if not item.is_success:
            return item
        if item.value is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Record not found.", {"id": review_item_id}))
        return await self._operations.execute(
            ResolveReviewCommand(review_item_id=review_item_id, card_version=item.value.card_version, option_id=option_id),
            Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD))
