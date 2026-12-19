from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app.shared.result import ErrorDetail, ErrorType, Result


class UpgradeBackup:
    """A copy of the database before a new version of the desktop app first opens it (DL-182).

    Opening the database with a new version can add columns (SqliteDatabase), and an update is not undone, so the
    data as the previous version left it stays recoverable:
    - `<data>/backups/finance-<previous version>-<UTC time>.db`, made with SQLite's backup API (consistent in WAL);
    - the newest `KEEP` copies are kept;
    - `<data>/app-version` remembers the version that last opened the data.
    The files folder is not copied: stored files are never rewritten (Decision 5).
    """

    KEEP = 3
    MARKER = "app-version"

    def __init__(self, data_dir: Path, version: str) -> None:
        self._data = data_dir
        self._version = version

    def run(self) -> Result[bool, ErrorDetail]:
        """True when a copy was made; False on a fresh install or the same version."""
        marker = self._data / self.MARKER
        database = self._data / "finance.db"
        try:
            previous = marker.read_text(encoding="utf-8").strip() if marker.exists() else ""
            if previous == self._version:
                return Result.ok(False)
            copied = database.exists()
            if copied:
                self._copy(database, previous or "earlier")
                self._keep_newest()
            self._data.mkdir(parents=True, exist_ok=True)
            marker.write_text(self._version, encoding="utf-8")
            return Result.ok(copied)
        except (OSError, sqlite3.Error):
            return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail(
                "upgrade_backup_failed", "Morgana could not back up its data before the update; nothing was changed."))

    def _copy(self, database: Path, previous: str) -> None:
        folder = self._data / "backups"
        folder.mkdir(mode=0o700, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        target = folder / f"finance-{previous}-{stamp}.db"
        os.close(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))   # private before it holds data
        source = sqlite3.connect(database)
        copy = sqlite3.connect(target)
        try:
            source.backup(copy)
        finally:
            copy.close()
            source.close()

    def _keep_newest(self) -> None:
        copies = sorted((self._data / "backups").glob("finance-*.db"), key=lambda path: path.stat().st_mtime,
                        reverse=True)
        for old in copies[self.KEEP:]:
            old.unlink()
