from __future__ import annotations

import os
import secrets
from collections.abc import Callable
from pathlib import Path
from typing import IO

from fastapi import UploadFile

from app.shared.result import ErrorDetail, ErrorType, Result


class BackupUploads:
    """An uploaded backup, streamed to `<data>/.restore/` in chunks (never whole in memory), at most 2 GB (DL-157).
    Gives the restore a way to open it again, and to delete it when done."""

    MAX_BYTES = 2 * 1024**3
    _CHUNK = 1024 * 1024

    def __init__(self, data_dir: Path) -> None:
        self._directory = data_dir / ".restore"

    def clear(self) -> "BackupUploads":
        """At start: uploads left by an earlier run (a restore never confirmed) are deleted."""
        for path in self._directory.glob("*.zip") if self._directory.is_dir() else ():
            path.unlink(missing_ok=True)
        return self

    async def save(self, upload: UploadFile) -> Result[tuple[Callable[[], IO[bytes]], Callable[[], None]], ErrorDetail]:
        self._directory.mkdir(mode=0o700, exist_ok=True)
        path = self._directory / f"{secrets.token_hex(8)}.zip"
        size = 0
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
            with os.fdopen(descriptor, "wb") as out:
                while chunk := await upload.read(self._CHUNK):
                    size += len(chunk)
                    if size > self.MAX_BYTES:
                        out.close()
                        path.unlink(missing_ok=True)
                        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                            "backup_too_large", "A backup can be at most 2 GB."))
                    out.write(chunk)
        except OSError:
            path.unlink(missing_ok=True)
            return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail("storage_failure", "The backup could not be received."))
        return Result.ok((lambda: path.open("rb"), lambda: path.unlink(missing_ok=True)))
