from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.api.result_http_mapper import ResultHttpMapper
from app.application.query.history_queries import HistoryQueries
from app.shared.result import ErrorDetail, ErrorType, Result


class HistoryController:
    """`GET /api/history?record_id=` or `?group_id=` (api.md, FR-EDT-3): audit entries, newest first."""

    def __init__(self, history: HistoryQueries, mapper: ResultHttpMapper) -> None:
        self._history = history
        self._mapper = mapper
        self.router = APIRouter(prefix="/api/history", tags=["history"])
        self.router.add_api_route("", self.list, methods=["GET"])

    async def list(self, record_id: str | None = Query(default=None, max_length=64),
                   group_id: str | None = Query(default=None, max_length=64)) -> JSONResponse:
        if (record_id is None) == (group_id is None):
            return self._mapper.to_response(Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", "Give record_id or group_id.")))
        found = await (self._history.of_record(record_id) if record_id else self._history.of_group(str(group_id)))
        return self._mapper.to_response(found if not found.is_success else Result.ok({"entries": found.value}))
