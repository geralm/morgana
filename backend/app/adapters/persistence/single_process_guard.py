from __future__ import annotations

import fcntl
import os
from pathlib import Path
from typing import IO

from app.shared.result import ErrorDetail, ErrorType, Result


class SingleProcessGuard:
    """Ensures one process uses the data store, CSV or SQLite (AD-13, DL-25, DL-34).

    Holds an exclusive `flock` on `<data dir>/.lock` for the life of the process.
    A second worker (or a second process) cannot take it and must not start; under
    uvicorn a refused worker is restarted and refused again while the first serves.
    """

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._handle: IO[str] | None = None

    def acquire(self) -> Result[None, ErrorDetail]:
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            handle = open(self._directory / ".lock", "w", encoding="utf-8")
        except OSError:
            return Result.fail(ErrorType.DATABASE_ERROR, ErrorDetail("storage_failure", "The data store failed."))
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return Result.fail(
                ErrorType.CONFLICT,
                ErrorDetail(
                    "single_worker",
                    "The data store allows a single worker; another process is already using it.",
                ),
            )
        handle.write(str(os.getpid()))
        handle.flush()
        self._handle = handle
        return Result.ok(None)
