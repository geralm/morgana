from __future__ import annotations

from pathlib import Path

from app.shared.exclusive_file_lock import ExclusiveFileLock
from app.shared.result import ErrorDetail, ErrorType, Result


class SingleProcessGuard:
    """Ensures one process uses the data store (AD-13, DL-25, DL-34).

    Holds an exclusive lock on `<data dir>/.lock` for the life of the process.
    A second worker (or a second process) cannot take it and must not start; under
    uvicorn a refused worker is restarted and refused again while the first serves.
    """

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._lock: ExclusiveFileLock | None = None

    def acquire(self) -> Result[None, ErrorDetail]:
        lock = ExclusiveFileLock(self._directory / ".lock")
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            taken = lock.try_acquire()
        except OSError:
            return Result.fail(ErrorType.DATABASE_ERROR, ErrorDetail("storage_failure", "The data store failed."))
        if not taken:
            return Result.fail(
                ErrorType.CONFLICT,
                ErrorDetail(
                    "single_worker",
                    "The data store allows a single worker; another process is already using it.",
                ),
            )
        self._lock = lock
        return Result.ok(None)

    def release(self) -> None:
        """Lets the store go, for a tool that builds the app only to read it (OpenApiWriter): Windows cannot
        delete a folder holding a locked file."""
        if self._lock is not None:
            self._lock.release()
            self._lock = None
