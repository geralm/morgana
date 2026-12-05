from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.application.conversation.conversation_store import ConversationStore
from app.application.operations.commands.review import (
    BatchChoice,
    DismissReviewCommand,
    ResolveBatchCommand,
    ResolveReviewCommand,
    ReviseDecisionCommand,
)
from app.application.operations.context import Context, OperationResult
from app.application.operations.operations_service import OperationsService
from app.application.review.review_queries import ReviewQueries
from app.domain.models.enums import Actor, TriggerType
from app.shared.result import ErrorDetail, Result


@dataclass(frozen=True)
class Decided:
    result: OperationResult
    cards: list[dict[str, Any]]


class ReviewDecisions:
    """The owner's taps on cards, from chat or dashboard (FR-REV-1, AD-16). Every decision goes through
    the operations layer; the answer carries the cards as they are now. An outdated card's error carries
    its current version (OPS-4, api.md §1)."""

    def __init__(self, operations: OperationsService, queries: ReviewQueries, conversation: ConversationStore) -> None:
        self._operations = operations
        self._queries = queries
        self._conversation = conversation

    async def resolve(self, review_item_id: str, card_version: int, option_id: str,
                      from_chat: bool) -> Result[Decided, ErrorDetail]:
        command = ResolveReviewCommand(review_item_id=review_item_id, card_version=card_version, option_id=option_id)
        return await self._run(command, [review_item_id], from_chat)

    async def revise(self, review_item_id: str, card_version: int, option_id: str, from_chat: bool,
                     confirm_overwrite: bool = False) -> Result[Decided, ErrorDetail]:
        """"Review" on an agent decision (DL-101): another option replaces the agent's choice."""
        command = ReviseDecisionCommand(review_item_id=review_item_id, card_version=card_version, option_id=option_id,
                                        confirm_overwrite=confirm_overwrite)
        return await self._run(command, [review_item_id], from_chat)

    async def dismiss(self, review_item_id: str, from_chat: bool) -> Result[Decided, ErrorDetail]:
        return await self._run(DismissReviewCommand(review_item_id=review_item_id), [review_item_id], from_chat)

    async def resolve_batch(self, choices: list[BatchChoice], from_chat: bool) -> Result[Decided, ErrorDetail]:
        return await self._run(ResolveBatchCommand(choices=choices), [c.review_item_id for c in choices], from_chat)

    async def _run(self, command: Any, ids: list[str], from_chat: bool) -> Result[Decided, ErrorDetail]:
        ctx = Context(Actor.USER_CHAT if from_chat else Actor.USER_DASHBOARD,
                      TriggerType.REVIEW, ids[0] if len(ids) == 1 else None)
        done = await self._operations.execute(command, ctx)
        if not done.is_success:
            error = done.error_details
            if error is not None and error.code in ("card_outdated", "not_open") and "id" in error.details:
                current = await self._queries.card(str(error.details["id"]))
                if current.is_success:
                    error.details["card"] = current.value
            return done
        if done.value.review_item_ids:
            # DL-63: new cards (e.g. pending values after approving a receipt) join the tapped card's message;
            # in a batch, the first card's. A failure here loses no data: the cards stay in the review queue.
            await self._conversation.attach_cards(ids[0], list(done.value.review_item_ids))
        cards = await self._queries.cards(ids)
        return cards if not cards.is_success else Result.ok(Decided(done.value, cards.value))
