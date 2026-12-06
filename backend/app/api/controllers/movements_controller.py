from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.api.result_http_mapper import ResultHttpMapper
from app.application.query.history_queries import HistoryQueries
from app.application.query.movement_browser import MovementBrowser, MovementFilter
from app.domain.models.enums import MovementType
from app.shared.result import Result


class MovementsController:
    """`GET /api/movements` (filters, DL-123) and `GET /api/movements/{id}` with products, evidence, links and history
    (api.md, FR-DSH-1). The dashboard's forms are added in Epic 11 step 2."""

    def __init__(self, browser: MovementBrowser, history: HistoryQueries, mapper: ResultHttpMapper) -> None:
        self._browser = browser
        self._history = history
        self._mapper = mapper
        self.router = APIRouter(prefix="/api/movements", tags=["movements"])
        self.router.add_api_route("", self.list, methods=["GET"])
        self.router.add_api_route("/{movement_id}", self.get, methods=["GET"])

    async def list(self, date_from: dt.date | None = None, date_to: dt.date | None = None,
                   type: MovementType | None = None, account_id: str | None = Query(default=None, max_length=64),
                   category_id: str | None = Query(default=None, max_length=64),
                   text: str | None = Query(default=None, max_length=200), pending: bool = False,
                   include_deleted: bool = False, offset: int = Query(default=0, ge=0),
                   limit: int = Query(default=MovementBrowser.PAGE, ge=1, le=MovementBrowser.PAGE)) -> JSONResponse:
        filters = MovementFilter(date_from, date_to, type, account_id, category_id, text, pending, include_deleted)
        return self._mapper.to_response(await self._browser.page(filters, offset, limit))

    async def get(self, movement_id: str) -> JSONResponse:
        detail = await self._browser.detail(movement_id)
        if not detail.is_success:
            return self._mapper.to_response(detail)
        history = await self._history.of_record(movement_id)
        if not history.is_success:
            return self._mapper.to_response(history)
        return self._mapper.to_response(Result.ok({"movement": {**detail.value, "history": history.value}}))
