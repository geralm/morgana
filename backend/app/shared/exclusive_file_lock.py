from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import IO


class ExclusiveFileLock:
    """An exclusive lock on a file, held until `release` or the end of the process (the OS drops it even after a
    crash). `flock` on Linux and macOS, `msvcrt.locking` of the first byte on Windows. The file holds the owner's
    process id, for whoever looks."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._file: IO[bytes] | None = None

    def try_acquire(self) -> bool:
        """True when taken; False when another process holds it. OSError when the file cannot be opened."""
        handle = open(self._path, "a+b")   # never truncated before the lock is ours
        try:
            if sys.platform == "win32":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        handle.seek(0)
        handle.truncate()
        handle.write(str(os.getpid()).encode())
        handle.flush()
        self._file = handle
        return True

    def release(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None
