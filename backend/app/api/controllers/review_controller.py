from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.api.result_http_mapper import ResultHttpMapper
from app.application.review.review_queries import ReviewQueries
from app.domain.models.enums import ReviewStatus
from app.shared.result import Result


class ReviewController:
    """`/api/review-items` (api.md §2): the one queue for chat and dashboard (FR-REV-1)."""

    def __init__(self, queries: ReviewQueries, mapper: ResultHttpMapper) -> None:
        self._queries = queries
        self._mapper = mapper
        self.router = APIRouter(prefix="/api/review-items", tags=["review"])
        self.router.add_api_route("", self.list, methods=["GET"])

    async def list(self, status: Literal["open", "resolved", "dismissed", "all"] = Query(default="open")) -> JSONResponse:
        found = await self._queries.list(None if status == "all" else ReviewStatus(status))
        return self._mapper.to_response(found if not found.is_success else Result.ok({"cards": found.value}))
