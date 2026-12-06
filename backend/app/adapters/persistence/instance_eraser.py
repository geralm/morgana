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

    KEEP = frozenset({"secret.key", ".lock", ".restore"})   # .restore: uploaded backups waiting (DL-157)
    KEEP_FOR_RESTORE = KEEP | {"instance.json", "secrets.enc"}
    _ASIDE = ".previous"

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
                    if path.name in keep or path.name == self._ASIDE:
                        continue
                    if path.is_dir() and not path.is_symlink():
                        shutil.rmtree(path)
                    else:
                        path.unlink()
        except OSError:
            return Result.fail(ErrorType.INTERNAL_ERROR,
                               ErrorDetail("erase_failed", "Some files could not be deleted; try again."))
        return Result.ok(None)

    # ---- IDataSetAside (DL-157): restore from Settings -------------------------------------------------------------

    def put_aside(self) -> Result[None, ErrorDetail]:
        """Closes the store and moves the data into `.previous` folders on the same volumes (a rename, not a copy)."""
        self._units.close()
        try:
            self.discard()
            for directory, keep in self._data_places():
                aside = directory / self._ASIDE
                aside.mkdir(parents=True)   # the files folder may not exist yet (no document stored)
                for path in list(directory.iterdir()):
                    if path.name not in keep and path.name != self._ASIDE:
                        path.rename(aside / path.name)
        except OSError:
            self.bring_back()
            return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail("restore_failed", "The current data could not be set aside."))
        return Result.ok(None)

    def bring_back(self) -> Result[None, ErrorDetail]:
        """Deletes what a failed restore wrote and moves the previous data back."""
        self._units.close()
        try:
            for directory, keep in self._data_places():
                aside = directory / self._ASIDE
                if not aside.exists():
                    continue
                for path in list(directory.iterdir()):
                    if path.name not in keep and path.name != self._ASIDE:
                        shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()
                for path in list(aside.iterdir()):
                    path.rename(directory / path.name)
                aside.rmdir()
        except OSError:
            return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail(
                "restore_failed", "The previous data could not be put back; it is kept in the .previous folders."))
        return Result.ok(None)

    def discard(self) -> None:
        for directory, _ in self._data_places():
            shutil.rmtree(directory / self._ASIDE, ignore_errors=True)

    def _data_places(self) -> tuple[tuple[Path, frozenset[str]], ...]:
        return ((self._data_dir, self.KEEP_FOR_RESTORE), (self._files_dir, frozenset()))
