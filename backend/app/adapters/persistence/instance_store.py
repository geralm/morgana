from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from app.adapters.persistence.table_unit_of_work import TableStore, TableUnitOfWorkFactory
from app.shared.result import ErrorDetail, Result


class InstanceStore:
    """`IInstanceStore` (DL-37, DL-158): the SQLite file `<data>/finance.db` exists once setup has started.

    Nothing creates the file before setup; `create_and_open` is the only call that may create it.
    `store` builds the table store over that file; opening hands it to the shared `TableUnitOfWorkFactory`.
    """

    def __init__(self, path: Path, units: TableUnitOfWorkFactory, store: Callable[[Path], TableStore]) -> None:
        self._path = path
        self._units = units
        self._store = store

    def exists(self) -> Result[bool, ErrorDetail]:
        return Result.ok(self._path.exists())

    def create_and_open(self) -> Result[None, ErrorDetail]:
        self._open()
        return Result.ok(None)

    def open_existing(self) -> Result[bool, ErrorDetail]:
        if not self._path.exists():
            return Result.ok(False)
        self._open()
        return Result.ok(True)

    def is_open(self) -> bool:
        return self._units.is_open()

    def _open(self) -> None:
        if not self._units.is_open():
            self._units.open(self._store(self._path))
