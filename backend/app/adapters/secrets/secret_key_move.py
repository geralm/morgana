from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from app.shared.result import ErrorDetail, ErrorType, Result

_logger = logging.getLogger("app.secrets")


class SecretKeyMove:
    """Moves the instance key from the data volume to its own volume, once (DL-162).

    Instances set up before DL-162 keep `secret.key` in the data folder. At start, before the key is read, it is
    copied to the keys folder (mode 0600, synced), read back and compared, and only then deleted from the data folder.
    A copy left by an interrupted move is finished the same way. Two different keys stop the start: the stored files
    and secrets need the one that encrypted them, and choosing is the owner's call.
    """

    def __init__(self, legacy: Path, target: Path) -> None:
        self._legacy = legacy
        self._target = target

    def run(self) -> Result[bool, ErrorDetail]:
        """True when this call moved (or finished moving) the key; False when there was nothing to move."""
        try:
            if not self._legacy.exists():
                return Result.ok(False)
            key = self._legacy.read_bytes()
            if not self._target.exists():
                self._copy(key)
            if self._target.read_bytes() != key:
                return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                    "secret_key_conflict",
                    "Two different instance keys exist, in the data and keys volumes; keep the one that "
                    "encrypted the data and remove the other."))
            self._legacy.unlink()
        except OSError:
            return Result.fail(ErrorType.INTERNAL_ERROR,
                               ErrorDetail("secret_key_unavailable", "The instance key cannot be moved."))
        _logger.info("secret_key_moved")
        return Result.ok(True)

    def _copy(self, key: bytes) -> None:
        self._target.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._target.with_name(self._target.name + ".tmp")
        temporary.unlink(missing_ok=True)   # left by a move interrupted before the rename
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(key)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, self._target)
        if sys.platform == "win32":
            return   # Windows cannot open a folder to flush it; NTFS journals the rename itself
        folder = os.open(self._target.parent, os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)
