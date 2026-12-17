from __future__ import annotations

from typing import Literal

from fastapi import Query
from fastapi.responses import JSONResponse

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.message_schemas import AcceptedReply
from app.api.schemas.unprocessed_schemas import UnprocessedClosed, UnprocessedList
from app.application.operations.commands.intake import DismissUnprocessedCommand, ResolveUnprocessedCommand
from app.application.operations.context import Context
from app.application.operations.operations_service import OperationsService
from app.application.unprocessed.unprocessed_queries import UnprocessedQueries
from app.application.unprocessed.unprocessed_retry import UnprocessedRetry
from app.domain.models.enums import Actor, TriggerType, UnprocessedStatus
from app.shared.result import Result


class UnprocessedController:
    """`GET /api/unprocessed`, `POST /api/unprocessed/{id}/retry|dismiss|resolve` (api.md, DL-92, DL-93): what
    could not be processed, and the owner's three ways out of it (FR-ERR-2). Owner session only."""

    def __init__(self, queries: UnprocessedQueries, retry: UnprocessedRetry, operations: OperationsService,
                 mapper: ResultHttpMapper) -> None:
        self._queries = queries
        self._retry = retry
        self._operations = operations
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/unprocessed", tags=["unprocessed"])
        self.router.add_api_route("", self.list, methods=["GET"], response_model=UnprocessedList)
        self.router.add_api_route("/{unprocessed_id}/retry", self.retry, methods=["POST"], response_model=AcceptedReply, status_code=202)
        self.router.add_api_route("/{unprocessed_id}/dismiss", self.dismiss, methods=["POST"], response_model=UnprocessedClosed)
        self.router.add_api_route("/{unprocessed_id}/resolve", self.resolve, methods=["POST"], response_model=UnprocessedClosed)

    async def list(self, status: Literal["open", "all"] = Query("open")) -> JSONResponse:
        listed = await self._queries.list(UnprocessedStatus.OPEN if status == "open" else None)
        count = await self._queries.open_count()
        if not listed.is_success or not count.is_success:
            return self._mapper.to_response(listed if not listed.is_success else count)
        return self._mapper.to_response(Result.ok({"items": listed.value, "open_count": count.value}))

    async def retry(self, unprocessed_id: str) -> JSONResponse:
        accepted = await self._retry.retry(unprocessed_id)
        if not accepted.is_success:
            return self._mapper.to_response(accepted)
        return JSONResponse({"message_id": accepted.value.message_id, "reply_id": accepted.value.reply_id},
                            status_code=202)

    async def dismiss(self, unprocessed_id: str) -> JSONResponse:
        return await self._close(DismissUnprocessedCommand(unprocessed_id=unprocessed_id), unprocessed_id)

    async def resolve(self, unprocessed_id: str) -> JSONResponse:
        return await self._close(ResolveUnprocessedCommand(unprocessed_id=unprocessed_id), unprocessed_id)

    async def _close(self, command: DismissUnprocessedCommand | ResolveUnprocessedCommand, unprocessed_id: str) -> JSONResponse:
        done = await self._operations.execute(command, Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD, unprocessed_id))
        if not done.is_success:
            return self._mapper.to_response(done)
        item = await self._queries.item(unprocessed_id)
        return self._mapper.to_response(item if not item.is_success else Result.ok(
            {"item": item.value, "operation_group_id": done.value.group_id}))
