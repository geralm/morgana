from __future__ import annotations

from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.movement_schemas import ItemCheck
from app.api.schemas.operation_schemas import WriteResult
from app.api.write_response import WriteResponse
from app.application.dashboard.dashboard_writes import DashboardWrites, ItemForm
from app.domain.models.enums import LinkKind


class ItemBody(BaseModel):
    line_total: str | None = Field(default=None, max_length=20)
    unit_price: str | None = Field(default=None, max_length=20)
    quantity: str | None = Field(default=None, max_length=20)
    category_id: str | None = Field(default=None, max_length=64)
    tag_ids: list[str] | None = Field(default=None, max_length=10)


class LinkBody(BaseModel):
    kind: LinkKind
    from_movement_id: str = Field(max_length=64)   # the refund or reimbursement
    to_movement_id: str = Field(max_length=64)     # the expense
    confirmed_over_limit: bool = False             # VAL-2: the owner confirms a link over the expense (DL-8)


class RecordsController:
    """`PATCH /api/items/{id}` (values, category and tags: the hint learns the category, FR-DSH-4), `POST /api/links`
    and `DELETE /api/links/{id}` (api.md), as `user_dashboard`."""

    def __init__(self, writes: DashboardWrites, answer: WriteResponse, mapper: ResultHttpMapper) -> None:
        self._mapper = mapper
        self._writes = writes
        self._answer = answer
        self.router = ContractRouter(prefix="/api", tags=["records"])
        self.router.add_api_route("/items/{item_id}", self.patch_item, methods=["PATCH"], response_model=WriteResult)
        self.router.add_api_route("/items/{item_id}/check", self.check_item, methods=["POST"], response_model=ItemCheck)
        self.router.add_api_route("/links", self.link, methods=["POST"], response_model=WriteResult, status_code=201)
        self.router.add_api_route("/links/{link_id}", self.unlink, methods=["DELETE"], response_model=WriteResult)

    async def patch_item(self, item_id: str, body: ItemBody) -> JSONResponse:
        return await self._answer.of(await self._writes.edit_item(item_id, ItemForm(**body.model_dump())))

    async def check_item(self, item_id: str, body: ItemBody) -> JSONResponse:
        """DL-154: what an edit of this product line would save, without saving."""
        return self._mapper.to_response(await self._writes.check_item(item_id, ItemForm(**body.model_dump())))

    async def link(self, body: LinkBody) -> JSONResponse:
        return await self._answer.of(await self._writes.link(body.kind, body.from_movement_id, body.to_movement_id,
                                                             body.confirmed_over_limit), 201)

    async def unlink(self, link_id: str) -> JSONResponse:
        return await self._answer.of(await self._writes.unlink(link_id))
