from __future__ import annotations

import csv
import os
from pathlib import Path
from typing import Any

from app.adapters.persistence.row_codec import RowCodec
from app.adapters.persistence.table_unit_of_work import TableChange, TableStoreError
from app.adapters.persistence.table_registry import TableSpec

_SINGLE_ROW_KEY = "1"


class CsvTableStore:
    """One CSV file per table in `<data_dir>/csv/` (architecture.md §3, AD-13).

    On save, each changed table is written to `<file>.tmp` and replaced with
    `os.replace`. Accepted risk: a crash between two files can leave them
    inconsistent (AD-13). Meta is written last.
    """

    def __init__(self, directory: Path, codec: RowCodec) -> None:
        self._directory = directory
        self._codec = codec

    def load(self, spec: TableSpec) -> dict[str, dict[str, Any]]:
        path = self._path(spec)
        if not path.exists():
            return {}
        try:
            with path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                rows = [self._codec.from_cells(spec.entity, cells) for cells in reader]
        except (OSError, csv.Error, ValueError) as error:
            raise TableStoreError(spec.name) from error
        if spec.single_row:
            return {_SINGLE_ROW_KEY: rows[0]} if rows else {}
        return {row["id"]: row for row in rows}

    def save(self, changes: list[TableChange]) -> None:
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            for change in sorted(changes, key=lambda c: c.spec.name == "meta"):
                self._write(change)
        except (OSError, csv.Error, ValueError) as error:
            raise TableStoreError("save") from error

    def _write(self, change: TableChange) -> None:
        spec = change.spec
        path = self._path(spec)
        temporary = path.with_name(path.name + ".tmp")
        with temporary.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=self._codec.columns(spec.entity))
            writer.writeheader()
            for row in change.rows.values():
                writer.writerow(self._codec.to_csv(spec.entity, row))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)

    def _path(self, spec: TableSpec) -> Path:
        return self._directory / f"{spec.name}.csv"
