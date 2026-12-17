from __future__ import annotations

from app.application.operations.commands.catalog import SeedCatalogCommand
from app.application.operations.context import Context
from app.application.operations.operations_service import OperationsService
from app.domain.models.enums import Actor, TriggerType
from app.shared.result import ErrorDetail, Result


class CatalogSeeder:
    """Seeds the standard catalog through the operations layer (rule 1, FR-CLS-1, DL-74): at setup, after
    the language is chosen, and at start for instances set up before Epic 6. Does nothing once seeded."""

    def __init__(self, operations: OperationsService) -> None:
        self._operations = operations

    async def ensure_seeded(self) -> Result[None, ErrorDetail]:
        done = await self._operations.execute(SeedCatalogCommand(), Context(Actor.SYSTEM, TriggerType.SYSTEM))
        if not done.is_success:
            return done.propagate()
        return Result.ok(None)
