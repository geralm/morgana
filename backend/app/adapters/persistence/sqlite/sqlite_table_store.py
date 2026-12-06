from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from app.adapters.persistence.row_codec import RowCodec
from app.adapters.persistence.table_registry import TABLES, TableSpec
from app.adapters.persistence.table_unit_of_work import TableChange, TableStoreError

_SINGLE_ROW_KEY = "1"


class SqliteTableStore:
    """All tables in one SQLite file, `<data_dir>/finance.db` (architecture.md §3, AD-4).

    WAL mode; each save is one `BEGIN IMMEDIATE` transaction, so a commit is
    all-or-nothing (NFR-3). A short-lived connection per call keeps it safe to use
    from worker threads. Uses the standard library only (DL-25).
    """

    def __init__(self, path: Path, codec: RowCodec) -> None:
        self._path = path
        self._codec = codec
        self._schema_ready = False

    def load(self, spec: TableSpec) -> dict[str, dict[str, Any]]:
        columns = self._codec.columns(spec.entity)
        sql = f"SELECT {', '.join(self._quote(c) for c in columns)} FROM {self._quote(spec.name)}"
        try:
            with closing(self._connect()) as connection:
                records = connection.execute(sql).fetchall()
        except (sqlite3.Error, OSError) as error:
            raise TableStoreError(spec.name) from error
        rows = [self._codec.from_cells(spec.entity, dict(zip(columns, record))) for record in records]
        if spec.single_row:
            return {_SINGLE_ROW_KEY: rows[0]} if rows else {}
        return {row["id"]: row for row in rows}

    def save(self, changes: list[TableChange]) -> None:
        try:
            with closing(self._connect()) as connection:
                connection.execute("BEGIN IMMEDIATE")
                try:
                    for change in changes:
                        self._apply(connection, change)
                    connection.execute("COMMIT")
                except BaseException:
                    connection.execute("ROLLBACK")
                    raise
        except (sqlite3.Error, OSError) as error:
            raise TableStoreError("save") from error

    def _apply(self, connection: sqlite3.Connection, change: TableChange) -> None:
        spec = change.spec
        table = self._quote(spec.name)
        columns = self._codec.columns(spec.entity)
        insert = (
            f"INSERT OR REPLACE INTO {table} ({', '.join(self._quote(c) for c in columns)}) "
            f"VALUES ({', '.join('?' for _ in columns)})"
        )
        if spec.single_row:
            connection.execute(f"DELETE FROM {table}")
            keys: set[str] = set(change.rows)
        else:
            for key in change.removed:
                connection.execute(f"DELETE FROM {table} WHERE id = ?", (key,))
            keys = change.upserted
        for key in keys:
            cells = self._codec.to_sql(spec.entity, change.rows[key])
            connection.execute(insert, [cells[c] for c in columns])

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._path, isolation_level=None, timeout=10)
        if not self._schema_ready:
            self._create_schema(connection)
            self._schema_ready = True
        return connection

    def _create_schema(self, connection: sqlite3.Connection) -> None:
        connection.execute("PRAGMA journal_mode=WAL")
        for spec in TABLES.values():
            definitions = []
            for column in self._codec.columns(spec.entity):
                definition = f"{self._quote(column)} {self._codec.sql_type(spec.entity, column)}"
                if column == "id" and not spec.single_row:
                    definition += " PRIMARY KEY"
                definitions.append(definition)
            connection.execute(f"CREATE TABLE IF NOT EXISTS {self._quote(spec.name)} ({', '.join(definitions)})")
            # Additive schema changes: a field added in a later epic becomes a new empty column.
            existing = {row[1] for row in connection.execute(f"PRAGMA table_info({self._quote(spec.name)})")}
            for column in self._codec.columns(spec.entity):
                if column not in existing:
                    connection.execute(f"ALTER TABLE {self._quote(spec.name)} ADD COLUMN "
                                       f"{self._quote(column)} {self._codec.sql_type(spec.entity, column)}")

    @staticmethod
    def _quote(identifier: str) -> str:
        return '"' + identifier.replace('"', '""') + '"'
