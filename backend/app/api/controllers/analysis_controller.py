from __future__ import annotations

import dataclasses
import datetime as dt
import re
from typing import Any
from urllib.parse import quote

from fastapi import Depends, Query
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.analysis_schemas import ExportAnswer, QueryAnswer
from app.application.conversation.message_service import MessageService
from app.application.query.analysis_filters import AnalysisFilters
from app.application.query.excel_exporter import ExcelExporter
from app.application.query.query_engine import QueryEngine, QueryResult
from app.domain.models.enums import DecidedBy, MovementType
from app.domain.rules.month_periods import MonthPeriods, Period
from app.shared.result import ErrorDetail, ErrorType, Result


class FilterParams:
    """The query-string filters every analysis route shares (operations.md §8)."""

    def __init__(self, account: str | None = Query(None, max_length=80), text: str | None = Query(None, max_length=200),
                 merchant: str | None = Query(None, max_length=200), item_text: str | None = Query(None, max_length=200),
                 category_id: list[str] = Query([], max_length=64), tag_id: list[str] = Query([], max_length=64),
                 type: list[MovementType] = Query([]), decided_by: DecidedBy | None = None) -> None:
        self.value = AnalysisFilters(account=account, text=text, merchant=merchant, item_text=item_text,
                                     category_ids=tuple(category_id), tag_ids=tuple(tag_id), types=tuple(type),
                                     decided_by=decided_by)


class ExportBody(BaseModel):
    date_from: dt.date | None = None
    date_to: dt.date | None = None
    types: list[MovementType] = Field(default_factory=list)
    account: str | None = Field(default=None, max_length=80)
    merchant: str | None = Field(default=None, max_length=200)
    item_text: str | None = Field(default=None, max_length=200)
    category_ids: list[str] = Field(default_factory=list, max_length=50)
    tag_ids: list[str] = Field(default_factory=list, max_length=50)


class AnalysisController:
    """`GET /api/analysis/spending|compare|rank|price-history` and `POST/GET /api/exports` (api.md): the same
    `QueryEngine` and exporter calls the assistant's tools make, so chat and dashboard agree (FR-ANA-9)."""

    _PERIOD = re.compile(r"^(\d{4}-\d{2}-\d{2})\.\.(\d{4}-\d{2}-\d{2})$")

    def __init__(self, engine: QueryEngine, exporter: ExcelExporter, facts: MessageService,
                 mapper: ResultHttpMapper) -> None:
        self._engine = engine
        self._exporter = exporter
        self._facts = facts
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api", tags=["analysis"])
        self.router.add_api_route("/analysis/spending", self.spending, methods=["GET"], response_model=QueryAnswer)
        self.router.add_api_route("/analysis/compare", self.compare, methods=["GET"], response_model=QueryAnswer)
        self.router.add_api_route("/analysis/rank", self.rank, methods=["GET"], response_model=QueryAnswer)
        self.router.add_api_route("/analysis/price-history", self.price_history, methods=["GET"], response_model=QueryAnswer)
        self.router.add_api_route("/analysis/price-changes", self.price_changes, methods=["GET"], response_model=QueryAnswer)
        self.router.add_api_route("/exports", self.create_export, methods=["POST"], response_model=ExportAnswer, status_code=201)
        self.router.add_api_route("/exports/{export_id}", self.download, methods=["GET"], response_model=None)

    async def spending(self, date_from: dt.date | None = None, date_to: dt.date | None = None,
                       group_by: str | None = None, net: bool = True,
                       f: FilterParams = Depends()) -> JSONResponse:
        return await self._answer(self._engine.spending(date_from, date_to, f.value, group_by, net))

    async def compare(self, months: int | None = Query(None, ge=1, le=24),
                      period: list[str] = Query([], max_length=23), group_by: str | None = None, net: bool = True,
                      f: FilterParams = Depends()) -> JSONResponse:
        periods = await self._periods(months, period)
        if not periods.is_success:
            return self._mapper.to_response(periods)
        return await self._answer(self._engine.compare_periods(periods.value, f.value, group_by, net))

    async def price_changes(self, top_n: int = Query(5, ge=1, le=50), date_from: dt.date | None = None,
                            date_to: dt.date | None = None, f: FilterParams = Depends()) -> JSONResponse:
        """DL-151: products whose price per unit paid changed between their last two readable purchases."""
        return await self._answer(self._engine.price_changes(top_n, date_from, date_to, f.value))

    async def rank(self, by: str = "product", metric: str = "count", top_n: int = Query(10, ge=1, le=100),
                   date_from: dt.date | None = None, date_to: dt.date | None = None, net: bool = True,
                   f: FilterParams = Depends()) -> JSONResponse:
        return await self._answer(self._engine.rank(by, metric, date_from, date_to, f.value, top_n, net))

    async def price_history(self, basis: str = "paid_unit_price", item_text: str | None = Query(None, max_length=200),
                            equivalence_group_id: str | None = Query(None, max_length=64),
                            date_from: dt.date | None = None, date_to: dt.date | None = None,
                            f: FilterParams = Depends()) -> JSONResponse:
        return await self._answer(self._engine.price_history(basis, item_text, equivalence_group_id, date_from,
                                                             date_to, f.value))

    async def create_export(self, body: ExportBody) -> JSONResponse:
        filters = AnalysisFilters(account=body.account, merchant=body.merchant, item_text=body.item_text,
                                  category_ids=tuple(body.category_ids), tag_ids=tuple(body.tag_ids),
                                  types=tuple(body.types),
                                  extra={k: str(v) for k, v in body.model_dump(exclude_none=True).items()
                                         if v not in ([], None)})
        return self._mapper.to_response(await self._exporter.export(body.date_from, body.date_to, filters), 201)

    async def download(self, export_id: str) -> Response:
        found = await self._exporter.read(export_id)
        if not found.is_success:
            return self._mapper.to_response(found)
        return Response(found.value, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(self._exporter.filename(export_id))}",
                                 "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})

    async def _answer(self, call: Any) -> JSONResponse:
        """The engine's result as is, plus the home currency its minor units are in."""
        facts = await self._facts.turn_facts()
        if not facts.is_success:
            return self._mapper.to_response(facts)
        result: Result[QueryResult, ErrorDetail] = await call
        if not result.is_success:
            return self._mapper.to_response(result)
        return self._mapper.to_response(Result.ok({"currency": facts.value.home_currency,
                                                   **dataclasses.asdict(result.value)}))

    async def _periods(self, months: int | None, raw: list[str]) -> Result[list[Period], ErrorDetail]:
        """Either `months=N` (DL-88, the current month partial) or explicit `period=YYYY-MM-DD..YYYY-MM-DD`."""
        if (months is None) == (not raw):
            return self._invalid("Give months or one or more periods.")
        facts = await self._facts.turn_facts()
        if not facts.is_success:
            return facts.propagate()
        today = facts.value.today
        if months is not None:
            return Result.ok(MonthPeriods().last(months, today))
        periods: list[Period] = []
        for text in raw:
            match = self._PERIOD.match(text)
            if not match:
                return self._invalid("Periods look like 2026-07-01..2026-07-31.")
            start, end = (dt.date.fromisoformat(match.group(i)) for i in (1, 2))
            if end < start:
                return self._invalid("A period ends after it starts.")
            periods.append(Period(start, end, text, end > today))
        return Result.ok(periods)

    @staticmethod
    def _invalid(message: str) -> Result[Any, ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", message))
