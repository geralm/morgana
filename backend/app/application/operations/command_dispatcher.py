from __future__ import annotations

from typing import Any

from app.application.operations.commands.bulk import BulkCommand
from app.application.operations.handler_context import HandlerContext
from app.shared.result import ErrorDetail, ErrorType, Result


class CommandDispatcher:
    """Runs a command (or a bulk of commands) through its handler inside the caller's unit of work.

    Shared by `OperationsService` and by proposal approval, which runs the stored command (DL-42).
    """

    def __init__(self) -> None:
        self._handlers: dict[type, Any] = {}

    def register(self, command_type: type, handler: Any) -> None:
        self._handlers[command_type] = handler

    async def run(self, command: Any, hc: HandlerContext) -> Result[None, ErrorDetail]:
        commands = command.commands if isinstance(command, BulkCommand) else [command]
        for single in commands:
            if isinstance(single, BulkCommand):
                return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", "Bulk cannot be nested."))
            handler = self._handlers.get(type(single))
            if handler is None:
                return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", "Unknown command."))
            done = await handler.handle(single, hc)
            if not done.is_success:
                return done.propagate()
        return Result.ok(None)
