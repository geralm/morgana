from __future__ import annotations

import shutil
from pathlib import Path

from app.adapters.persistence.table_unit_of_work import TableUnitOfWorkFactory
from app.shared.result import ErrorDetail, ErrorType, Result


class InstanceEraser:
    """`IInstanceEraser` (DL-152, operations.md §7 scope `account`): closes the store, then deletes every file of
    the instance: the CSV folder or SQLite file, `instance.json`, `secrets.enc`, debug traces and every stored file
    (documents, audio, exports). Kept: `secret.key` (it protects nothing once the files are gone, and the running
    process holds it) and the single-process `.lock`."""

    KEEP = frozenset({"secret.key", ".lock"})

    def __init__(self, data_dir: Path, files_dir: Path, units: TableUnitOfWorkFactory) -> None:
        self._data_dir = data_dir
        self._files_dir = files_dir
        self._units = units

    def erase(self) -> Result[None, ErrorDetail]:
        self._units.close()
        try:
            for directory, keep in ((self._data_dir, self.KEEP), (self._files_dir, frozenset())):
                if not directory.exists():
                    continue
                for path in directory.iterdir():
                    if path.name in keep:
                        continue
                    if path.is_dir() and not path.is_symlink():
                        shutil.rmtree(path)
                    else:
                        path.unlink()
        except OSError:
            return Result.fail(ErrorType.INTERNAL_ERROR,
                               ErrorDetail("erase_failed", "Some files could not be deleted; try again."))
        return Result.ok(None)
