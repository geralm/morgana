from __future__ import annotations

from typing import Any

from app.application.operations.commands.bulk import BulkCommand
from app.application.operations.commands.catalog import (
    CreateAccountCommand,
    CreateCategoryCommand,
    InitializeInstanceCommand,
    RenameCategoryCommand,
    SeedCatalogCommand,
    SetCategoryActiveCommand,
    UpdateSettingsCommand,
)
from app.application.operations.commands.classification import (
    ClassifyCommand,
    CreateEquivalenceGroupCommand,
    DeleteEquivalenceGroupCommand,
    DeleteHintCommand,
    UpdateHintCommand,
)
from app.application.operations.commands.movements import (
    AttachEvidenceCommand,
    EditFieldsCommand,
    LinkCommand,
    RegisterMovementsCommand,
    ReplaceItemsCommand,
    RestoreCommand,
    SetTypeCommand,
    SoftDeleteCommand,
    UnlinkCommand,
)
from app.shared.dataclass_codec import DataclassCodec
from app.shared.result import ErrorDetail, ErrorType, Result

COMMAND_TYPES: dict[str, type] = {
    c.name: c
    for c in (
        RegisterMovementsCommand,
        AttachEvidenceCommand,
        EditFieldsCommand,
        ReplaceItemsCommand,
        SetTypeCommand,
        SoftDeleteCommand,
        RestoreCommand,
        LinkCommand,
        UnlinkCommand,
        CreateAccountCommand,
        CreateCategoryCommand,
        UpdateSettingsCommand,
        InitializeInstanceCommand,
        SeedCatalogCommand,
        RenameCategoryCommand,
        SetCategoryActiveCommand,
        ClassifyCommand,
        UpdateHintCommand,
        DeleteHintCommand,
        CreateEquivalenceGroupCommand,
        DeleteEquivalenceGroupCommand,
    )
}


class CommandSerializer:
    """Commands ↔ JSON, for `review_item.proposed_operation_json` and plan steps (data-schema.md §3)."""

    def __init__(self, codec: DataclassCodec) -> None:
        self._codec = codec

    def register(self, command_type: type) -> None:
        """Adds a command type defined in another module (e.g. undo commands)."""
        COMMAND_TYPES[command_type.name] = command_type  # type: ignore[attr-defined]

    def to_json(self, command: Any) -> dict[str, Any]:
        if isinstance(command, BulkCommand):
            return {"command": BulkCommand.name, "label": command.label,
                    "commands": [self.to_json(c) for c in command.commands]}
        return {"command": command.name, **self._codec.to_dict(command)}

    def from_json(self, data: dict[str, Any]) -> Result[Any, ErrorDetail]:
        name = data.get("command")
        if name == BulkCommand.name:
            commands = []
            for item in data.get("commands", []):
                parsed = self.from_json(item)
                if not parsed.is_success:
                    return parsed.propagate()
                commands.append(parsed.value)
            return Result.ok(BulkCommand(label=str(data.get("label", "")), commands=commands))
        command_type = COMMAND_TYPES.get(str(name))
        if command_type is None:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", "Unknown command."))
        return self._codec.from_dict(command_type, {k: v for k, v in data.items() if k != "command"})
