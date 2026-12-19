from __future__ import annotations

import datetime as dt

from fastapi import Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.movement_schemas import MovementAnswer, MovementPage
from app.api.schemas.operation_schemas import WriteResult
from app.api.write_response import WriteResponse
from app.application.dashboard.dashboard_writes import DashboardWrites, MovementForm, ProductForm
from app.application.query.history_queries import HistoryQueries
from app.application.query.movement_browser import MovementBrowser, MovementFilter, MovementStatus
from app.domain.models.enums import MovementType
from app.shared.result import Result


class MovementBody(BaseModel):
    """The movement form (FR-DSH-2). Amounts as text in the home currency; in a PATCH, missing fields stay."""

    type: MovementType | None = None
    amount: str | None = Field(default=None, max_length=20)
    date: dt.date | None = None
    merchant: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=500)
    account_id: str | None = Field(default=None, max_length=64)
    counter_account_id: str | None = Field(default=None, max_length=64)
    category_id: str | None = Field(default=None, max_length=64)
    tag_ids: list[str] | None = Field(default=None, max_length=10)

    def form(self) -> MovementForm:
        return MovementForm(**self.model_dump())


class ProductBody(BaseModel):
    """`POST /api/movements/product` (DL-149): a product bought, as one expense with that product line."""

    name: str = Field(min_length=1, max_length=200)
    price: str = Field(min_length=1, max_length=20)
    date: dt.date
    quantity: str | None = Field(default=None, max_length=20)
    merchant: str | None = Field(default=None, max_length=200)
    account_id: str | None = Field(default=None, max_length=64)
    category_id: str | None = Field(default=None, max_length=64)


class MovementsController:
    """`GET /api/movements` (filters, DL-123), `GET /api/movements/{id}` with products, evidence, links and history;
    `POST`, `PATCH`, `DELETE` (soft) and `POST /{id}/restore` as `user_dashboard` (api.md, FR-DSH-1, FR-DSH-2)."""

    def __init__(self, browser: MovementBrowser, history: HistoryQueries, writes: DashboardWrites,
                 answer: WriteResponse, mapper: ResultHttpMapper) -> None:
        self._writes = writes
        self._answer = answer
        self._browser = browser
        self._history = history
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/movements", tags=["movements"])
        self.router.add_api_route("", self.list, methods=["GET"], response_model=MovementPage)
        self.router.add_api_route("/{movement_id}", self.get, methods=["GET"], response_model=MovementAnswer)
        self.router.add_api_route("", self.create, methods=["POST"], response_model=WriteResult, status_code=201)
        self.router.add_api_route("/product", self.create_product, methods=["POST"], response_model=WriteResult, status_code=201)
        self.router.add_api_route("/{movement_id}", self.patch, methods=["PATCH"], response_model=WriteResult)
        self.router.add_api_route("/{movement_id}", self.delete, methods=["DELETE"], response_model=WriteResult)
        self.router.add_api_route("/{movement_id}/restore", self.restore, methods=["POST"], response_model=WriteResult)

    async def create(self, body: MovementBody) -> JSONResponse:
        return await self._answer.of(await self._writes.register(body.form()), 201)

    async def create_product(self, body: ProductBody) -> JSONResponse:
        return await self._answer.of(await self._writes.register_product(ProductForm(**body.model_dump())), 201)

    async def patch(self, movement_id: str, body: MovementBody) -> JSONResponse:
        return await self._answer.of(await self._writes.edit(movement_id, body.form()))

    async def delete(self, movement_id: str) -> JSONResponse:
        return await self._answer.of(await self._writes.delete(movement_id))

    async def restore(self, movement_id: str) -> JSONResponse:
        return await self._answer.of(await self._writes.restore(movement_id))

    async def list(self, date_from: dt.date | None = None, date_to: dt.date | None = None,
                   type: MovementType | None = None, account_id: str | None = Query(default=None, max_length=64),
                   category_id: str | None = Query(default=None, max_length=64),
                   text: str | None = Query(default=None, max_length=200), pending: bool = False,
                   status: MovementStatus | None = None, include_deleted: bool = False, offset: int = Query(default=0, ge=0),
                   limit: int = Query(default=MovementBrowser.PAGE, ge=1, le=MovementBrowser.PAGE)) -> JSONResponse:
        filters = MovementFilter(date_from, date_to, type, account_id, category_id, text, pending, status=status,
                                 include_deleted=include_deleted)
        return self._mapper.to_response(await self._browser.page(filters, offset, limit))

    async def get(self, movement_id: str) -> JSONResponse:
        detail = await self._browser.detail(movement_id)
        if not detail.is_success:
            return self._mapper.to_response(detail)
        history = await self._history.of_record(movement_id)
        if not history.is_success:
            return self._mapper.to_response(history)
        return self._mapper.to_response(Result.ok({"movement": {**detail.value, "history": history.value}}))
