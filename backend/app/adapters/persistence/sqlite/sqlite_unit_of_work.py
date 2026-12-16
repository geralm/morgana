from __future__ import annotations

import asyncio
import dataclasses
from types import TracebackType
from typing import Any

from app.adapters.persistence.sqlite.sqlite_database import SqliteDatabase
from app.adapters.persistence.sqlite.sqlite_repositories import (
    SqliteAppendOnlyRepository,
    SqliteFailure,
    SqliteMetaRepository,
    SqliteRepository,
    SqliteSingleRowRepository,
    SqliteTable,
)
from app.adapters.persistence.sqlite.sqlite_session import SqliteSession, SqliteStorageError
from app.adapters.persistence.table_registry import TABLES
from app.domain.models.settings import Settings
from app.shared.dataclass_codec import DataclassCodec
from app.shared.result import ErrorDetail, ErrorType, Result


class SqliteUnitOfWork:
    """`IUnitOfWork` and `IReadOnlyUnitOfWork` (ports.md): one SQLite transaction (NFR-3).

    Reads see the unit's own writes. Leaving without `commit()` rolls everything back.
    One process-wide `asyncio.Lock` serializes units of work (AD-13).
    """

    def __init__(self, database: SqliteDatabase, lock: asyncio.Lock, codec: DataclassCodec, writable: bool) -> None:
        self._lock = lock
        self._writable = writable
        self._session = SqliteSession(database, writable)
        self._written: set[str] = set()
        self._committed = False
        for attribute, spec in TABLES.items():
            if spec.single_row:
                continue
            repository: SqliteRepository[Any] = SqliteRepository(self._table(database, attribute, codec), writable)
            value: Any = SqliteAppendOnlyRepository(repository, writable) if attribute == "audit" else repository
            setattr(self, attribute, value)
        self.settings: SqliteSingleRowRepository[Settings] = SqliteSingleRowRepository(
            self._table(database, "settings", codec), writable)
        self.meta = SqliteMetaRepository(self._table(database, "meta", codec), writable)

    async def __aenter__(self) -> "SqliteUnitOfWork":
        await self._lock.acquire()
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        try:
            await self._session.close()   # rolls back anything not committed
        finally:
            self._lock.release()

    async def commit(self) -> Result[int, ErrorDetail]:
        """Commits; increments `meta.data_version` when a financial table changed (ports.md, DL-41)."""
        if not self._writable:
            return SqliteFailure.read_only()
        if self._committed:
            return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail("unexpected", "Already committed."))
        meta = await self.meta.get()
        if not meta.is_success:
            return meta.propagate()
        new_version = meta.value.data_version
        # Only financial tables advance the data version (DL-41): logins, usage and chat do not.
        if any(s.versioned and s.name in self._written for s in TABLES.values() if s.name != "meta"):
            new_version += 1
            saved = await self.meta.save(dataclasses.replace(meta.value, data_version=new_version))
            if not saved.is_success:
                return saved.propagate()
        try:
            await self._session.commit()
        except SqliteStorageError:
            return SqliteFailure.storage()
        self._committed = True
        return Result.ok(new_version)

    def _table(self, database: SqliteDatabase, attribute: str, codec: DataclassCodec) -> SqliteTable:
        return SqliteTable(self._session, database, TABLES[attribute], codec, self._written)


class SqliteUnitOfWorkFactory:
    """`IUnitOfWorkFactory` (DL-25): one lock for every unit of work of this process.

    Starts without a database; `open` gives it one once setup has created it (DL-37).
    Asking for a unit of work before that is a programmer error: the setup gate prevents it.
    """

    def __init__(self, codec: DataclassCodec) -> None:
        self._codec = codec
        self._lock = asyncio.Lock()
        self._database: SqliteDatabase | None = None

    def open(self, database: SqliteDatabase) -> None:
        self._database = database

    def is_open(self) -> bool:
        return self._database is not None

    def close(self) -> None:
        """Account purge and restore (DL-152, DL-157): forgets the database, so nothing reads or writes until it
        is opened again. Units of work close their own connections, so none stays open on the file."""
        self._database = None

    def begin(self) -> SqliteUnitOfWork:
        return SqliteUnitOfWork(self._require(), self._lock, self._codec, writable=True)

    def read(self) -> SqliteUnitOfWork:
        return SqliteUnitOfWork(self._require(), self._lock, self._codec, writable=False)

    def _require(self) -> SqliteDatabase:
        if self._database is None:
            raise RuntimeError("No store is open: the instance is not set up (DL-37).")
        return self._database
