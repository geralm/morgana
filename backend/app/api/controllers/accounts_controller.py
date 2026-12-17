from __future__ import annotations

from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.catalog_schemas import AccountList, EquivalenceList
from app.api.schemas.operation_schemas import WriteResult
from app.api.write_response import WriteResponse
from app.application.catalog.catalog_queries import CatalogQueries
from app.application.dashboard.dashboard_writes import DashboardWrites
from app.application.operations.commands.catalog import UpdateAccountCommand
from app.application.operations.commands.classification import UpdateEquivalenceGroupCommand
from app.domain.models.enums import AccountKind
from app.shared.result import Result


class AccountBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: AccountKind = AccountKind.OTHER
    identifier: str | None = Field(default=None, max_length=40)   # stored as the last 4 digits only (INV-10)


class AccountPatchBody(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    kind: AccountKind | None = None
    identifier: str | None = Field(default=None, max_length=40)   # "" clears it
    active: bool | None = None


class GroupBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    item_texts: list[str] = Field(min_length=1, max_length=50)   # DL-155: one text is a display name


class GroupPatchBody(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    item_texts: list[str] | None = Field(default=None, min_length=1, max_length=50)


class AccountsController:
    """`GET/POST /api/accounts`, `PATCH /api/accounts/{id}`; `GET/POST /api/equivalences`,
    `PATCH/DELETE /api/equivalences/{id}` (api.md, FR-SET-2, FR-CLS-9, DL-122), as `user_dashboard`."""

    def __init__(self, queries: CatalogQueries, writes: DashboardWrites, answer: WriteResponse,
                 mapper: ResultHttpMapper) -> None:
        self._queries = queries
        self._writes = writes
        self._answer = answer
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api", tags=["accounts"])
        self.router.add_api_route("/accounts", self.accounts, methods=["GET"], response_model=AccountList)
        self.router.add_api_route("/accounts", self.create_account, methods=["POST"], response_model=WriteResult, status_code=201)
        self.router.add_api_route("/accounts/{account_id}", self.patch_account, methods=["PATCH"], response_model=WriteResult)
        self.router.add_api_route("/equivalences", self.equivalences, methods=["GET"], response_model=EquivalenceList)
        self.router.add_api_route("/equivalences", self.create_group, methods=["POST"], response_model=WriteResult, status_code=201)
        self.router.add_api_route("/equivalences/{group_id}", self.patch_group, methods=["PATCH"], response_model=WriteResult)
        self.router.add_api_route("/equivalences/{group_id}", self.delete_group, methods=["DELETE"], response_model=WriteResult)

    async def accounts(self) -> JSONResponse:
        found = await self._queries.accounts()
        return self._mapper.to_response(found if not found.is_success else Result.ok({"accounts": found.value}))

    async def create_account(self, body: AccountBody) -> JSONResponse:
        return await self._answer.of(await self._writes.create_account(body.name, body.kind, body.identifier), 201)

    async def patch_account(self, account_id: str, body: AccountPatchBody) -> JSONResponse:
        return await self._answer.of(await self._writes.update_account(UpdateAccountCommand(
            account_id=account_id, account_name=body.name, kind=body.kind, identifier=body.identifier,
            active=body.active)))

    async def equivalences(self) -> JSONResponse:
        found = await self._queries.equivalences()
        return self._mapper.to_response(found if not found.is_success else Result.ok({"groups": found.value}))

    async def create_group(self, body: GroupBody) -> JSONResponse:
        return await self._answer.of(await self._writes.create_group(body.name, body.item_texts), 201)

    async def patch_group(self, group_id: str, body: GroupPatchBody) -> JSONResponse:
        return await self._answer.of(await self._writes.update_group(UpdateEquivalenceGroupCommand(
            equivalence_group_id=group_id, group_name=body.name, item_texts=body.item_texts)))

    async def delete_group(self, group_id: str) -> JSONResponse:
        return await self._answer.of(await self._writes.delete_group(group_id))
