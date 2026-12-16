from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path

from app.adapters.persistence.table_unit_of_work import TableStore, TableUnitOfWorkFactory
from app.domain.models.enums import PersistenceKind
from app.shared.result import ErrorDetail, ErrorType, Result


class InstanceStoreManager:
    """`IInstanceStore` (DL-37): the choice lives in `<data>/instance.json` (not secret, mode 0600).

    `stores` builds the table store for a choice (CSV folder or SQLite file); opening hands it
    to the shared `TableUnitOfWorkFactory`. Switching stores after the choice is out of scope
    (architecture.md §3), so the recorded choice always wins.
    """

    def __init__(self, path: Path, units: TableUnitOfWorkFactory,
                 stores: Callable[[PersistenceKind], TableStore]) -> None:
        self._path = path
        self._units = units
        self._stores = stores

    def chosen(self) -> Result[PersistenceKind | None, ErrorDetail]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            return Result.ok(PersistenceKind(data["persistence"]))
        except FileNotFoundError:
            return Result.ok(None)
        except (OSError, ValueError, KeyError, TypeError):
            return Result.fail(ErrorType.INTERNAL_ERROR,
                               ErrorDetail("instance_file_invalid", "instance.json cannot be read."))

    def choose_and_open(self, requested: PersistenceKind) -> Result[PersistenceKind, ErrorDetail]:
        current = self.chosen()
        if not current.is_success:
            return current.propagate()
        kind = current.value
        if kind is None:
            kind = requested
            try:
                self._write(kind)
            except OSError:
                return Result.fail(ErrorType.DATABASE_ERROR,
                                   ErrorDetail("storage_failure", "The instance file cannot be written."))
        self._open(kind)
        return Result.ok(kind)

    def open_chosen(self) -> Result[bool, ErrorDetail]:
        current = self.chosen()
        if not current.is_success or current.value is None:
            return current if not current.is_success else Result.ok(False)
        self._open(current.value)
        return Result.ok(True)

    def is_open(self) -> bool:
        return self._units.is_open()

    def _open(self, kind: PersistenceKind) -> None:
        if not self._units.is_open():
            self._units.open(self._stores(kind))

    def _write(self, kind: PersistenceKind) -> None:
        temporary = self._path.with_name(self._path.name + ".tmp")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump({"persistence": kind.value}, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, self._path)
