from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.api.result_http_mapper import ResultHttpMapper
from app.application.review.proposal_queue import ProposalQueue
from app.shared.result import Result


class ProposalsController:
    """Settings → Debug proposal list (DL-42): `GET /api/debug/proposals`,
    `POST /api/debug/proposals/{id}/approve|reject`. Replaced by review cards in Epic 3."""

    def __init__(self, queue: ProposalQueue, mapper: ResultHttpMapper) -> None:
        self._queue = queue
        self._mapper = mapper
        self.router = APIRouter(prefix="/api/debug/proposals", tags=["debug"])
        self.router.add_api_route("", self.list, methods=["GET"])
        self.router.add_api_route("/{review_item_id}/approve", self.approve, methods=["POST"])
        self.router.add_api_route("/{review_item_id}/reject", self.reject, methods=["POST"])

    async def list(self) -> JSONResponse:
        found = await self._queue.open()
        return self._mapper.to_response(found if not found.is_success else Result.ok({"proposals": found.value}))

    async def approve(self, review_item_id: str) -> JSONResponse:
        return self._mapper.to_response(await self._queue.approve(review_item_id))

    async def reject(self, review_item_id: str) -> JSONResponse:
        return self._mapper.to_response(await self._queue.reject(review_item_id))
