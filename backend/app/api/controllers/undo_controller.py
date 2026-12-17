from __future__ import annotations

from typing import Literal

from fastapi import Query
from fastapi.responses import JSONResponse

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.operation_schemas import OperationAnswer
from app.application.operations.commands.undo import UndoGroupCommand
from app.application.operations.context import Context
from app.application.operations.operations_service import OperationsService
from app.domain.models.enums import Actor, TriggerType


class UndoController:
    """`POST /api/undo/groups/{id}` (api.md): the owner undoes one operation group, e.g. an agent decision from the
    completion report (FR-MOD-5, DL-106). `preview=true` writes nothing and lists the changes; when later changes
    would be overwritten the answer is 409 `undo_conflicts` and the owner confirms with `confirm=true` (§6, DL-11)."""

    def __init__(self, operations: OperationsService, mapper: ResultHttpMapper) -> None:
        self._operations = operations
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/undo", tags=["undo"])
        self.router.add_api_route("/groups/{group_id}", self.undo_group, methods=["POST"], response_model=OperationAnswer)

    async def undo_group(self, group_id: str, preview: bool = Query(False), confirm: bool = Query(False),
                         source: Literal["chat", "dashboard"] = Query("chat")) -> JSONResponse:
        ctx = Context(Actor.USER_CHAT if source == "chat" else Actor.USER_DASHBOARD, TriggerType.DASHBOARD
                      if source == "dashboard" else TriggerType.REVIEW, group_id)
        return self._mapper.to_response(await self._operations.execute(
            UndoGroupCommand(group_id=group_id, preview=preview, confirm_overwrite=confirm), ctx))
