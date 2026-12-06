from __future__ import annotations

import asyncio
import os
from pathlib import Path

from app.shared.result import ErrorDetail, ErrorType, Result


class LocalStorageProvider:
    """`IStorageProvider` on the local `files` volume (AD-5, ports.md §Files).

    Keys are relative paths such as `documents/2026/12/<id>.jpg`; a key that would
    leave the root folder is refused. Writes go to a temporary file first and are
    swapped in with `os.replace`, so a stored original is never half-written.
    """

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    async def put(self, key: str, data: bytes, mime_type: str) -> Result[None, ErrorDetail]:
        path = self._path(key)
        if path is None:
            return self._invalid_key()
        try:
            await asyncio.to_thread(self._write, path, data)
        except OSError:
            return self._storage_failure()
        return Result.ok(None)

    async def get(self, key: str) -> Result[bytes, ErrorDetail]:
        path = self._path(key)
        if path is None:
            return self._invalid_key()
        try:
            return Result.ok(await asyncio.to_thread(path.read_bytes))
        except FileNotFoundError:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "File not found."))
        except OSError:
            return self._storage_failure()

    async def delete(self, key: str) -> Result[None, ErrorDetail]:
        """Purge only (INV-8)."""
        path = self._path(key)
        if path is None:
            return self._invalid_key()
        try:
            await asyncio.to_thread(path.unlink, True)
        except OSError:
            return self._storage_failure()
        return Result.ok(None)

    async def exists(self, key: str) -> Result[bool, ErrorDetail]:
        path = self._path(key)
        if path is None:
            return self._invalid_key()
        return Result.ok(await asyncio.to_thread(path.is_file))

    def _path(self, key: str) -> Path | None:
        if not key or key.startswith("/") or "\\" in key:
            return None
        path = (self._root / key).resolve()
        return path if path.is_relative_to(self._root) and path != self._root else None

    @staticmethod
    def _write(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        with temporary.open("wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)

    @staticmethod
    def _invalid_key() -> Result:  # type: ignore[type-arg]
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", "Invalid storage key."))

    @staticmethod
    def _storage_failure() -> Result:  # type: ignore[type-arg]
        return Result.fail(ErrorType.DATABASE_ERROR, ErrorDetail("storage_failure", "File storage failed."))
