from __future__ import annotations

from typing import Any

from app.application.operations.commands.movements import RegisterMovementsCommand
from app.application.operations.context import Context, OperationResult
from app.application.operations.operation_executor import OperationExecutor
from app.application.operations.registration_workflow import RegistrationWorkflow
from app.domain.models.enums import Actor
from app.shared.result import ErrorDetail, Result


class OperationsService:
    """THE write path (INV-5, NFR-2, rule 1). Every change to financial data goes through `execute`.

    New movements from the owner or the agent go through `RegistrationWorkflow` (matching first, FR-DUP-1);
    every other command, and the system's own registrations, straight to `OperationExecutor`.
    """

    def __init__(self, executor: OperationExecutor, registration: RegistrationWorkflow) -> None:
        self._executor = executor
        self._registration = registration

    async def execute(self, command: Any, ctx: Context) -> Result[OperationResult, ErrorDetail]:
        if isinstance(command, RegisterMovementsCommand) and ctx.actor is not Actor.SYSTEM:
            return await self._registration.register(command, ctx)
        return await self._executor.execute(command, ctx)
