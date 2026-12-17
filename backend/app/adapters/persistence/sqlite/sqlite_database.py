from __future__ import annotations

import sqlite3
from pathlib import Path

from app.adapters.persistence.row_codec import RowCodec
from app.adapters.persistence.table_registry import TABLES


class SqliteDatabase:
    """The instance's tables in one SQLite file, `<data_dir>/finance.db` (architecture.md §3, AD-4, DL-158).

    WAL mode. The schema follows the domain models: a table per entry of `TABLES`, a column per field, and a
    field added in a later version becomes a new empty column. Uses the standard library only (DL-25).
    """

    def __init__(self, path: Path, codec: RowCodec) -> None:
        self.path = path
        self.codec = codec
        self._schema_ready = False

    def connect(self) -> sqlite3.Connection:
        """A new connection in autocommit mode, so transactions are begun explicitly. Raises `sqlite3.Error`.

        `check_same_thread=False`: a unit of work runs its statements in worker threads, one at a time.
        """
        connection = sqlite3.connect(self.path, isolation_level=None, timeout=10, check_same_thread=False)
        if not self._schema_ready:
            self._create_schema(connection)
            self._schema_ready = True
        return connection

    def _create_schema(self, connection: sqlite3.Connection) -> None:
        connection.execute("PRAGMA journal_mode=WAL")
        for spec in TABLES.values():
            table = self.quote(spec.name)
            definitions = []
            for column in self.codec.columns(spec.entity):
                definition = f"{self.quote(column)} {self.codec.sql_type(spec.entity, column)}"
                if column == "id" and not spec.single_row:
                    definition += " PRIMARY KEY"
                definitions.append(definition)
            connection.execute(f"CREATE TABLE IF NOT EXISTS {table} ({', '.join(definitions)})")
            existing = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
            for column in self.codec.columns(spec.entity):
                if column not in existing:
                    connection.execute(f"ALTER TABLE {table} ADD COLUMN "
                                       f"{self.quote(column)} {self.codec.sql_type(spec.entity, column)}")

    @staticmethod
    def quote(identifier: str) -> str:
        return '"' + identifier.replace('"', '""') + '"'
