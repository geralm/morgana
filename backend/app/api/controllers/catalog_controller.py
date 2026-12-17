from __future__ import annotations

from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.catalog_schemas import CategoryList, HintList
from app.api.schemas.operation_schemas import OperationAnswer
from app.application.catalog.catalog_service import CatalogService
from app.application.classification.hint_service import HintService
from app.domain.models.enums import CategoryKind
from app.shared.result import Result


class CategoryBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: CategoryKind = CategoryKind.CATEGORY
    parent_id: str | None = Field(default=None, max_length=64)


class CategoryPatchBody(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    active: bool | None = None


class HintPatchBody(BaseModel):
    category_id: str = Field(min_length=1, max_length=64)


class CatalogController:
    """`GET/POST /api/categories`, `PATCH /api/categories/{id}` (FR-CLS-1); `GET /api/hints`,
    `PATCH/DELETE /api/hints/{id}` (FR-CLS-6, DL-80) (api.md)."""

    def __init__(self, catalog: CatalogService, hints: HintService, mapper: ResultHttpMapper) -> None:
        self._catalog = catalog
        self._hints = hints
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api", tags=["categories"])
        self.router.add_api_route("/categories", self.list, methods=["GET"], response_model=CategoryList)
        self.router.add_api_route("/categories", self.create, methods=["POST"], response_model=OperationAnswer, status_code=201)
        self.router.add_api_route("/categories/{category_id}", self.patch, methods=["PATCH"], response_model=OperationAnswer)
        self.router.add_api_route("/hints", self.list_hints, methods=["GET"], response_model=HintList)
        self.router.add_api_route("/hints/{hint_id}", self.patch_hint, methods=["PATCH"], response_model=OperationAnswer)
        self.router.add_api_route("/hints/{hint_id}", self.delete_hint, methods=["DELETE"], response_model=OperationAnswer)

    async def list(self) -> JSONResponse:
        found = await self._catalog.list()
        return self._mapper.to_response(found if not found.is_success else Result.ok({"categories": found.value}))

    async def create(self, body: CategoryBody) -> JSONResponse:
        return self._mapper.to_response(await self._catalog.create(body.name, body.kind, body.parent_id), 201)

    async def patch(self, category_id: str, body: CategoryPatchBody) -> JSONResponse:
        return self._mapper.to_response(await self._catalog.change(category_id, body.name, body.active))

    async def list_hints(self) -> JSONResponse:
        found = await self._hints.list()
        return self._mapper.to_response(found if not found.is_success else Result.ok({"hints": found.value}))

    async def patch_hint(self, hint_id: str, body: HintPatchBody) -> JSONResponse:
        return self._mapper.to_response(await self._hints.change(hint_id, body.category_id))

    async def delete_hint(self, hint_id: str) -> JSONResponse:
        return self._mapper.to_response(await self._hints.delete(hint_id))
