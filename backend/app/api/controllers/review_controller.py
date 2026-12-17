from __future__ import annotations

from typing import Literal

from fastapi import Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.card_schemas import CardList
from app.api.schemas.message_schemas import ReminderAnswer
from app.api.schemas.review_schemas import ReviewDecision
from app.application.operations.commands.review import BatchChoice
from app.application.review.review_decisions import ReviewDecisions
from app.application.review.review_queries import ReviewQueries
from app.application.review.review_reminder import ReviewReminder
from app.domain.models.enums import ReviewStatus
from app.shared.result import Result

Source = Literal["chat", "dashboard"]


class ResolveBody(BaseModel):
    card_version: int = Field(ge=1)
    option_id: str = Field(min_length=1, max_length=64)


class ReviseBody(ResolveBody):
    confirm_overwrite: bool = False


class BatchEntry(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    card_version: int = Field(ge=1)
    option_id: str = Field(min_length=1, max_length=64)


class ReviewController:
    """`/api/review-items` (api.md §2): one queue for chat and dashboard (FR-REV-1).

    `?source=chat|dashboard` says where the owner tapped; it becomes the audit actor.
    """

    def __init__(self, queries: ReviewQueries, decisions: ReviewDecisions, reminder: ReviewReminder,
                 mapper: ResultHttpMapper) -> None:
        self._queries = queries
        self._reminder = reminder
        self._decisions = decisions
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/review-items", tags=["review"])
        self.router.add_api_route("", self.list, methods=["GET"], response_model=CardList)
        self.router.add_api_route("/resolve-batch", self.resolve_batch, methods=["POST"], response_model=ReviewDecision)
        self.router.add_api_route("/remind", self.remind, methods=["POST"], response_model=ReminderAnswer)
        self.router.add_api_route("/{review_item_id}/resolve", self.resolve, methods=["POST"], response_model=ReviewDecision)
        self.router.add_api_route("/{review_item_id}/dismiss", self.dismiss, methods=["POST"], response_model=ReviewDecision)
        self.router.add_api_route("/{review_item_id}/revise", self.revise, methods=["POST"], response_model=ReviewDecision)

    async def list(self, status: Literal["open", "resolved", "dismissed", "all"] = Query(default="open")) -> JSONResponse:
        found = await self._queries.list(None if status == "all" else ReviewStatus(status))
        return self._mapper.to_response(found if not found.is_success else Result.ok({"cards": found.value}))

    async def remind(self) -> JSONResponse:
        """Called when the chat opens (DL-50): the reminder message, or null when none is due."""
        found = await self._reminder.remind_if_due()
        if not found.is_success:
            return self._mapper.to_response(found)
        r = found.value
        return self._mapper.to_response(Result.ok({"message": None if r is None else {
            "id": r.message_id, "role": "assistant", "content": r.content, "document_ids": [], "cards": [],
            "created_at": r.created_at}}))

    async def resolve(self, review_item_id: str, body: ResolveBody,
                      source: Source = Query(default="dashboard")) -> JSONResponse:
        return self._mapper.to_response(await self._decisions.resolve(
            review_item_id, body.card_version, body.option_id, source == "chat"))

    async def revise(self, review_item_id: str, body: ReviseBody,
                     source: Source = Query(default="dashboard")) -> JSONResponse:
        return self._mapper.to_response(await self._decisions.revise(
            review_item_id, body.card_version, body.option_id, source == "chat", body.confirm_overwrite))

    async def dismiss(self, review_item_id: str, source: Source = Query(default="dashboard")) -> JSONResponse:
        return self._mapper.to_response(await self._decisions.dismiss(review_item_id, source == "chat"))

    async def resolve_batch(self, body: list[BatchEntry], source: Source = Query(default="dashboard")) -> JSONResponse:
        choices = [BatchChoice(review_item_id=e.id, card_version=e.card_version, option_id=e.option_id) for e in body]
        return self._mapper.to_response(await self._decisions.resolve_batch(choices, source == "chat"))
