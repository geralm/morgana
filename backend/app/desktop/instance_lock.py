from __future__ import annotations

from pathlib import Path

from app.shared.exclusive_file_lock import ExclusiveFileLock


class InstanceLock:
    """One desktop server per user (DL-181): the app runs one worker over one database (AD-13), so a second
    launch must not start a second server. The OS drops the lock when the process ends, even after a crash."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = ExclusiveFileLock(path)

    def acquire(self) -> bool:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        try:
            return self._lock.try_acquire()
        except OSError:
            return False

    def release(self) -> None:
        self._lock.release()
