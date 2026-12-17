from __future__ import annotations

from fastapi import Query
from fastapi.responses import JSONResponse

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.movement_schemas import HistoryList
from app.api.schemas.operation_schemas import WriteResult
from app.api.write_response import WriteResponse
from app.application.dashboard.dashboard_writes import DashboardWrites
from app.application.query.history_queries import HistoryQueries
from app.shared.result import ErrorDetail, ErrorType, Result


class HistoryController:
    """`GET /api/history?record_id=` or `?group_id=` (api.md, FR-EDT-3): audit entries, newest first."""

    def __init__(self, history: HistoryQueries, writes: DashboardWrites, answer: WriteResponse,
                 mapper: ResultHttpMapper) -> None:
        self._writes = writes
        self._answer = answer
        self._history = history
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/history", tags=["history"])
        self.router.add_api_route("", self.list, methods=["GET"], response_model=HistoryList)
        self.undo_router = ContractRouter(prefix="/api/undo", tags=["undo"])
        self.undo_router.add_api_route("/records/{record_id}", self.revert, methods=["POST"], response_model=WriteResult)

    async def revert(self, record_id: str, record_type: str = Query(default="movement", max_length=40),
                     to_version: int = Query(ge=1), preview: bool = Query(default=True)) -> JSONResponse:
        """`POST /api/undo/records/{id}?to_version=&preview=true` (api.md, FR-EDT-4): preview, then apply."""
        return await self._answer.of(await self._writes.revert(record_type, record_id, to_version, preview))

    async def list(self, record_id: str | None = Query(default=None, max_length=64),
                   group_id: str | None = Query(default=None, max_length=64)) -> JSONResponse:
        if (record_id is None) == (group_id is None):
            return self._mapper.to_response(Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", "Give record_id or group_id.")))
        found = await (self._history.of_record(record_id) if record_id else self._history.of_group(str(group_id)))
        return self._mapper.to_response(found if not found.is_success else Result.ok({"entries": found.value}))
