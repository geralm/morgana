from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.api.result_http_mapper import ResultHttpMapper
from app.application.catalog.catalog_queries import CatalogQueries
from app.shared.result import Result


class AccountsController:
    """`GET /api/accounts` and `GET /api/equivalences` (api.md, FR-SET-2, FR-CLS-9). Their forms arrive in Epic 11
    step 2."""

    def __init__(self, queries: CatalogQueries, mapper: ResultHttpMapper) -> None:
        self._queries = queries
        self._mapper = mapper
        self.router = APIRouter(prefix="/api", tags=["accounts"])
        self.router.add_api_route("/accounts", self.accounts, methods=["GET"])
        self.router.add_api_route("/equivalences", self.equivalences, methods=["GET"])

    async def accounts(self) -> JSONResponse:
        found = await self._queries.accounts()
        return self._mapper.to_response(found if not found.is_success else Result.ok({"accounts": found.value}))

    async def equivalences(self) -> JSONResponse:
        found = await self._queries.equivalences()
        return self._mapper.to_response(found if not found.is_success else Result.ok({"groups": found.value}))
