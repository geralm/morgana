from __future__ import annotations

import asyncio
import sqlite3
from typing import Any

from app.adapters.persistence.sqlite.sqlite_database import SqliteDatabase


class SqliteStorageError(Exception):
    """Any SQLite or file failure inside a session; the repositories turn it into a failed Result (conventions §2)."""


class SqliteConstraintError(SqliteStorageError):
    """A constraint refused a write: an id that already exists."""


class SqliteSession:
    """The connection and transaction of one unit of work (NFR-3).

    Connects and begins on the first statement, so a unit of work that touches nothing opens nothing.
    A writing session begins with `BEGIN IMMEDIATE` (it holds the write lock from the start); a reading one with
    `BEGIN`, so all its reads see one snapshot. Statements run in worker threads, one at a time.
    """

    def __init__(self, database: SqliteDatabase, writable: bool) -> None:
        self._database = database
        self._writable = writable
        self._connection: sqlite3.Connection | None = None

    async def fetch(self, sql: str, params: list[Any]) -> list[tuple[Any, ...]]:
        return await asyncio.to_thread(self._fetch, sql, params)

    async def execute(self, sql: str, params: list[Any]) -> int:
        """Runs one write statement; returns the number of rows it changed."""
        return await asyncio.to_thread(self._execute, sql, params)

    async def commit(self) -> None:
        await asyncio.to_thread(self._finish, "COMMIT")

    async def close(self) -> None:
        """Rolls back whatever was not committed, then closes. Never raises: a failed rollback still leaves
        nothing behind, because SQLite drops an unfinished transaction when its connection closes."""
        await asyncio.to_thread(self._close)

    def _fetch(self, sql: str, params: list[Any]) -> list[tuple[Any, ...]]:
        try:
            return self._open().execute(sql, params).fetchall()
        except (sqlite3.Error, OSError) as error:
            raise SqliteStorageError(str(error)) from error

    def _execute(self, sql: str, params: list[Any]) -> int:
        try:
            return self._open().execute(sql, params).rowcount
        except sqlite3.IntegrityError as error:
            raise SqliteConstraintError(str(error)) from error
        except (sqlite3.Error, OSError) as error:
            raise SqliteStorageError(str(error)) from error

    def _finish(self, statement: str) -> None:
        if self._connection is None:
            return
        try:
            self._connection.execute(statement)
        except (sqlite3.Error, OSError) as error:
            raise SqliteStorageError(str(error)) from error

    def _open(self) -> sqlite3.Connection:
        if self._connection is None:
            connection = self._database.connect()
            try:
                connection.execute("BEGIN IMMEDIATE" if self._writable else "BEGIN")
            except sqlite3.Error:
                connection.close()
                raise
            self._connection = connection
        return self._connection

    def _close(self) -> None:
        connection, self._connection = self._connection, None
        if connection is None:
            return
        try:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        finally:
            connection.close()
