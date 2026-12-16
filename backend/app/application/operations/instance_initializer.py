from __future__ import annotations

from app.application.operations.commands.catalog import InitializeInstanceCommand
from app.application.operations.context import Context, OperationStatus
from app.application.operations.operations_service import OperationsService
from app.domain.models.enums import Actor, PersistenceKind, TriggerType
from app.shared.result import ErrorDetail, Result


class InstanceInitializer:
    """Seeding at setup (DL-37): settings in Pilot Mode, account "Main" as default (FR-SET-1).

    Goes through the operations layer like every write (rule 1, DL-25). Does nothing once done.
    """

    def __init__(self, operations: OperationsService) -> None:
        self._operations = operations

    async def ensure_initialized(self, persistence: PersistenceKind) -> Result[bool, ErrorDetail]:
        """True when this call seeded the store, False when it was already initialized."""
        done = await self._operations.execute(InitializeInstanceCommand(persistence=persistence),
                                              Context(Actor.SYSTEM, TriggerType.SYSTEM))
        if not done.is_success:
            return done.propagate()
        return Result.ok(done.value.status is OperationStatus.COMMITTED)
