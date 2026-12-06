from __future__ import annotations

from typing import Any

from fastapi.responses import JSONResponse

from app.api.result_http_mapper import ResultHttpMapper
from app.application.operations.context import OperationResult
from app.application.review.review_queries import ReviewQueries
from app.shared.result import ErrorDetail, Result


class WriteResponse:
    """A dashboard write's answer (FR-DSH-2): the operation result and, as they are now, the cards it opened (an
    uncertain duplicate, DL-120; a link over the expense's amount, VAL-2), so the form can show them."""

    def __init__(self, cards: ReviewQueries, mapper: ResultHttpMapper) -> None:
        self._cards = cards
        self._mapper = mapper

    async def of(self, result: Result[OperationResult, ErrorDetail], status: int = 200) -> JSONResponse:
        if not result.is_success:
            return self._mapper.to_response(result)
        value = result.value
        cards = await self._cards.cards(list(value.review_item_ids))
        body: dict[str, Any] = {"status": value.status.value, "group_id": value.group_id,
                                "created_ids": list(value.created_ids), "updated_ids": list(value.updated_ids),
                                "details": value.details, "changes": list(value.changes),
                                "cards": cards.value if cards.is_success else []}
        return self._mapper.to_response(Result.ok(body), status)
