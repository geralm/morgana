from __future__ import annotations

import dataclasses
import json
import types
import typing
from enum import Enum
from typing import Any


class _Kind(Enum):
    TEXT = "text"   # str, enums, dates, timestamps, decimals
    INT = "int"
    BOOL = "bool"
    JSON = "json"   # `_json` columns: lists and dicts


class RowCodec:
    """Converts between plain record dicts (`DataclassCodec` output) and stored cells.

    CSV cells are strings; SQLite cells are TEXT / INTEGER / NULL. Empty value =
    empty string in CSV, NULL in SQLite (data-schema.md §1), except for non-optional
    text fields, which keep an empty string.
    """

    def __init__(self) -> None:
        self._kinds: dict[type, dict[str, tuple[_Kind, bool]]] = {}

    def columns(self, entity: type) -> list[str]:
        return [f.name for f in dataclasses.fields(entity)]

    def sql_type(self, entity: type, column: str) -> str:
        kind, _ = self._kinds_for(entity)[column]
        return "INTEGER" if kind in (_Kind.INT, _Kind.BOOL) else "TEXT"

    # ---- plain → cells ----------------------------------------------------------

    def to_csv(self, entity: type, row: dict[str, Any]) -> dict[str, str]:
        cells: dict[str, str] = {}
        for column, (kind, _) in self._kinds_for(entity).items():
            value = row.get(column)
            if value is None:
                cells[column] = ""
            elif kind is _Kind.BOOL:
                cells[column] = "true" if value else "false"
            elif kind is _Kind.JSON:
                cells[column] = self._json(value)
            else:
                cells[column] = str(value)
        return cells

    def to_sql(self, entity: type, row: dict[str, Any]) -> dict[str, Any]:
        cells: dict[str, Any] = {}
        for column, (kind, _) in self._kinds_for(entity).items():
            value = row.get(column)
            if value is None:
                cells[column] = None
            elif kind is _Kind.BOOL:
                cells[column] = 1 if value else 0
            elif kind is _Kind.JSON:
                cells[column] = self._json(value)
            else:
                cells[column] = value
        return cells

    # ---- cells → plain ----------------------------------------------------------

    def from_cells(self, entity: type, cells: dict[str, Any]) -> dict[str, Any]:
        """Accepts CSV strings or SQLite values. Unknown columns are ignored; missing ones omitted."""
        row: dict[str, Any] = {}
        for column, (kind, optional) in self._kinds_for(entity).items():
            if column not in cells:
                continue
            value = cells[column]
            if not optional and (value is None or (value == "" and kind is not _Kind.TEXT)):
                # A column added later is empty in older rows (NULL in SQLite, an empty cell in a CSV file
                # rewritten since): use the field's default, as for a missing column.
                continue
            if value is None or (value == "" and (optional or kind is not _Kind.TEXT)):
                row[column] = None
            elif kind is _Kind.INT:
                row[column] = int(value)
            elif kind is _Kind.BOOL:
                row[column] = value in (1, "1", "true", True)
            elif kind is _Kind.JSON:
                row[column] = json.loads(value)
            else:
                row[column] = str(value)
        return row

    # ---- helpers ----------------------------------------------------------------

    def _json(self, value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def _kinds_for(self, entity: type) -> dict[str, tuple[_Kind, bool]]:
        if entity not in self._kinds:
            hints = typing.get_type_hints(entity)
            self._kinds[entity] = {f.name: self._kind(hints[f.name]) for f in dataclasses.fields(entity)}
        return self._kinds[entity]

    def _kind(self, hint: Any) -> tuple[_Kind, bool]:
        optional = False
        if typing.get_origin(hint) in (typing.Union, types.UnionType):
            args = [a for a in typing.get_args(hint) if a is not type(None)]
            optional = len(args) < len(typing.get_args(hint))
            hint = args[0]
        if typing.get_origin(hint) in (list, dict) or hint in (list, dict):
            return _Kind.JSON, optional
        if hint is bool:
            return _Kind.BOOL, optional
        if hint is int:
            return _Kind.INT, optional
        return _Kind.TEXT, optional
