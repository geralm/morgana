from __future__ import annotations

from dataclasses import dataclass

from app.application.operations.commands.bulk import BulkCommand
from app.application.operations.commands.catalog import (
    CreateCategoryCommand,
    RenameCategoryCommand,
    SetCategoryActiveCommand,
)
from app.application.operations.context import Context, OperationResult
from app.application.operations.operations_service import OperationsService
from app.domain.models.enums import Actor, CategoryKind, Lifecycle, TriggerType
from app.domain.models.filter import Filter
from app.domain.rules.tag_palette import TagPalette
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass(frozen=True)
class CatalogEntry:
    """One row of `GET /api/categories`."""

    id: str
    name: str
    parent_id: str | None
    kind: str
    origin: str
    active: bool
    color_slot: int | None = None   # tags only (DL-150)


class CatalogService:
    """The owner's catalog management in Settings (FR-CLS-1, api.md): reads the catalog and sends every change
    through the operations layer (rule 1) as the owner, audited and undoable."""

    _OWNER = Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD)

    def __init__(self, units: IUnitOfWorkFactory, operations: OperationsService) -> None:
        self._units = units
        self._operations = operations

    async def list(self) -> Result[list[CatalogEntry], ErrorDetail]:
        async with self._units.read() as uow:
            found = await uow.categories.find(Filter.all())
        if not found.is_success:
            return found.propagate()
        rows = sorted(found.value, key=lambda c: (c.kind.value, c.name.casefold()))
        slots = TagPalette().slots(found.value)
        return Result.ok([CatalogEntry(id=c.id, name=c.name, parent_id=c.parent_id, kind=c.kind.value,
                                       origin=c.origin.value, active=c.lifecycle is Lifecycle.ACTIVE,
                                       color_slot=slots.get(c.id)) for c in rows])

    async def create(self, name: str, kind: CategoryKind, parent_id: str | None) -> Result[OperationResult, ErrorDetail]:
        return await self._operations.execute(
            CreateCategoryCommand(category_name=name, kind=kind, parent_id=parent_id), self._OWNER)

    async def change(self, category_id: str, new_name: str | None,
                     active: bool | None) -> Result[OperationResult, ErrorDetail]:
        """A rename and a (de)activation sent together are one operation group (FR-EDT-6)."""
        commands: list[object] = []
        if new_name is not None:
            commands.append(RenameCategoryCommand(category_id=category_id, new_name=new_name))
        if active is not None:
            commands.append(SetCategoryActiveCommand(category_id=category_id, active=active))
        if not commands:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", "Nothing to change."))
        command = commands[0] if len(commands) == 1 else BulkCommand(label="category", commands=commands)
        return await self._operations.execute(command, self._OWNER)
