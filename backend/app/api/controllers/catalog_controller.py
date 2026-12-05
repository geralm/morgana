from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api.result_http_mapper import ResultHttpMapper
from app.application.catalog.catalog_service import CatalogService
from app.domain.models.enums import CategoryKind
from app.shared.result import Result


class CategoryBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: CategoryKind = CategoryKind.CATEGORY
    parent_id: str | None = Field(default=None, max_length=64)


class CategoryPatchBody(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    active: bool | None = None


class CatalogController:
    """`GET/POST /api/categories`, `PATCH /api/categories/{id}` (api.md, FR-CLS-1)."""

    def __init__(self, catalog: CatalogService, mapper: ResultHttpMapper) -> None:
        self._catalog = catalog
        self._mapper = mapper
        self.router = APIRouter(prefix="/api/categories", tags=["categories"])
        self.router.add_api_route("", self.list, methods=["GET"])
        self.router.add_api_route("", self.create, methods=["POST"])
        self.router.add_api_route("/{category_id}", self.patch, methods=["PATCH"])

    async def list(self) -> JSONResponse:
        found = await self._catalog.list()
        return self._mapper.to_response(found if not found.is_success else Result.ok({"categories": found.value}))

    async def create(self, body: CategoryBody) -> JSONResponse:
        return self._mapper.to_response(await self._catalog.create(body.name, body.kind, body.parent_id), 201)

    async def patch(self, category_id: str, body: CategoryPatchBody) -> JSONResponse:
        return self._mapper.to_response(await self._catalog.change(category_id, body.name, body.active))
