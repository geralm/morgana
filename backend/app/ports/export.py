"""Spreadsheet port (operations.md §8 `export`): plain sheets in, xlsx bytes out."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from app.shared.result import ErrorDetail, Result


@dataclass(frozen=True)
class Sheet:
    name: str
    header: list[str]
    rows: list[list[Any]]                                      # str, int, Decimal, date or None
    number_formats: dict[int, str] = field(default_factory=dict)   # column index → format, e.g. "#,##0.00"


class ISpreadsheetWriter(Protocol):
    def write(self, sheets: list[Sheet]) -> Result[bytes, ErrorDetail]: ...
