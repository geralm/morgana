from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.application.operations.commands.classification import DeleteHintCommand, UpdateHintCommand
from app.application.operations.context import Context, OperationResult
from app.application.operations.operations_service import OperationsService
from app.domain.models.enums import Actor, Lifecycle, TriggerType
from app.domain.models.filter import Filter
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.result import ErrorDetail, Result


@dataclass(frozen=True)
class HintEntry:
    """One row of `GET /api/hints` (Settings › Learned categories, DL-80)."""

    id: str
    key_type: str          # item_text | merchant
    text: str              # the normalized product text or shop name it matches
    category_id: str
    confirmations: int
    updated_at: datetime


class HintService:
    """The owner's view of hints (FR-CLS-6, DL-80): list, change, delete. Changes go through the operations
    layer as the owner, audited and undoable, and never touch a record (INV-6)."""

    _OWNER = Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD)

    def __init__(self, units: IUnitOfWorkFactory, operations: OperationsService) -> None:
        self._units = units
        self._operations = operations

    async def list(self) -> Result[list[HintEntry], ErrorDetail]:
        async with self._units.read() as uow:
            found = await uow.hints.find(Filter.where(lifecycle=Lifecycle.ACTIVE))
        if not found.is_success:
            return found.propagate()
        rows = sorted(found.value, key=lambda h: (h.key_type.value, h.key_norm))
        return Result.ok([HintEntry(id=h.id, key_type=h.key_type.value, text=h.key_norm, category_id=h.category_id,
                                    confirmations=h.confirmations, updated_at=h.updated_at) for h in rows])

    async def change(self, hint_id: str, category_id: str) -> Result[OperationResult, ErrorDetail]:
        return await self._operations.execute(UpdateHintCommand(hint_id=hint_id, category_id=category_id), self._OWNER)

    async def delete(self, hint_id: str) -> Result[OperationResult, ErrorDetail]:
        return await self._operations.execute(DeleteHintCommand(hint_id=hint_id), self._OWNER)
