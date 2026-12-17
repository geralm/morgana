from __future__ import annotations

import dataclasses
from typing import Any, Generic, TypeVar

from app.adapters.persistence.sqlite.sql_filter import SqlFilter
from app.adapters.persistence.sqlite.sqlite_database import SqliteDatabase
from app.adapters.persistence.sqlite.sqlite_session import SqliteConstraintError, SqliteSession, SqliteStorageError
from app.adapters.persistence.table_registry import TableSpec
from app.domain.models.filter import Filter
from app.domain.models.meta import Meta
from app.shared.dataclass_codec import DataclassCodec
from app.shared.result import ErrorDetail, ErrorType, Result

T = TypeVar("T")


class SqliteFailure:
    """The failed Results of this package (conventions §2 rule 3: no SQLite exception crosses a port)."""

    @staticmethod
    def storage() -> Result[Any, ErrorDetail]:
        return Result.fail(ErrorType.DATABASE_ERROR, ErrorDetail("storage_failure", "The data store failed."))

    @staticmethod
    def read_only() -> Result[Any, ErrorDetail]:
        return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail("unexpected", "This unit of work is read-only."))

    @staticmethod
    def not_found() -> Result[Any, ErrorDetail]:
        return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Record not found."))


class SqliteTable:
    """One table of one unit of work: SQL text, cell conversion, and the record of writes for `data_version`."""

    def __init__(self, session: SqliteSession, database: SqliteDatabase, spec: TableSpec, codec: DataclassCodec,
                 written: set[str]) -> None:
        self.session = session
        self.spec = spec
        self.codec = codec
        self.columns = database.codec.columns(spec.entity)
        self.name = database.quote(spec.name)
        self.select = f"SELECT {', '.join(database.quote(c) for c in self.columns)} FROM {self.name}"
        self.filters = SqlFilter(codec, self.columns)
        self._database = database
        self._written = written

    def cells(self, entity: Any) -> list[Any]:
        row = self._database.codec.to_sql(self.spec.entity, self.codec.to_dict(entity))
        return [row[c] for c in self.columns]

    def decode(self, record: tuple[Any, ...]) -> Result[Any, ErrorDetail]:
        row = self._database.codec.from_cells(self.spec.entity, dict(zip(self.columns, record)))
        decoded = self.codec.from_dict(self.spec.entity, row)
        return decoded if decoded.is_success else SqliteFailure.storage()

    def mark_written(self) -> None:
        self._written.add(self.spec.name)


class SqliteRepository(Generic[T]):
    """`IRepository` / `IReadRepository` over one table (ports.md)."""

    def __init__(self, table: SqliteTable, writable: bool) -> None:
        self._table = table
        self._writable = writable

    async def get(self, id: str) -> Result[T | None, ErrorDetail]:
        found = await self._fetch(f"{self._table.select} WHERE \"id\" = ?", [id])
        if not found.is_success:
            return found.propagate()
        return Result.ok(found.value[0] if found.value else None)

    async def find(
        self, where: Filter, order_by: list[str] | None = None, limit: int | None = None, offset: int = 0
    ) -> Result[list[T], ErrorDetail]:
        condition, params = self._table.filters.where(where)
        sql = self._table.select + condition + self._table.filters.order(order_by)
        if limit is not None or offset:
            sql += " LIMIT ? OFFSET ?"
            params = [*params, -1 if limit is None else limit, offset]
        return await self._fetch(sql, params)

    async def add(self, entity: T) -> Result[None, ErrorDetail]:
        if not self._writable:
            return SqliteFailure.read_only()
        columns = ", ".join(SqliteDatabase.quote(c) for c in self._table.columns)
        marks = ", ".join("?" for _ in self._table.columns)
        try:
            await self._table.session.execute(f"INSERT INTO {self._table.name} ({columns}) VALUES ({marks})",
                                              self._table.cells(entity))
        except SqliteConstraintError:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("already_exists", "A record with this id exists."))
        except SqliteStorageError:
            return SqliteFailure.storage()
        self._table.mark_written()
        return Result.ok(None)

    async def update(self, entity: T) -> Result[None, ErrorDetail]:
        if not self._writable:
            return SqliteFailure.read_only()
        assignments = ", ".join(f"{SqliteDatabase.quote(c)} = ?" for c in self._table.columns)
        cells = self._table.cells(entity)
        changed = await self._write(f"UPDATE {self._table.name} SET {assignments} WHERE \"id\" = ?",
                                    [*cells, cells[self._table.columns.index("id")]])
        return self._found(changed)

    async def remove(self, id: str) -> Result[None, ErrorDetail]:
        """Physical delete: purge only (INV-8)."""
        if not self._writable:
            return SqliteFailure.read_only()
        return self._found(await self._write(f"DELETE FROM {self._table.name} WHERE \"id\" = ?", [id]))

    async def _write(self, sql: str, params: list[Any]) -> Result[bool, ErrorDetail]:
        """True when a row changed; that counts as a write for `data_version`."""
        try:
            count = await self._table.session.execute(sql, params)
        except SqliteStorageError:
            return SqliteFailure.storage()
        if count:
            self._table.mark_written()
        return Result.ok(count > 0)

    @staticmethod
    def _found(changed: Result[bool, ErrorDetail]) -> Result[None, ErrorDetail]:
        if not changed.is_success:
            return changed.propagate()
        return Result.ok(None) if changed.value else SqliteFailure.not_found()

    async def _fetch(self, sql: str, params: list[Any]) -> Result[list[T], ErrorDetail]:
        try:
            records = await self._table.session.fetch(sql, params)
        except SqliteStorageError:
            return SqliteFailure.storage()
        entities: list[T] = []
        for record in records:
            decoded = self._table.decode(record)
            if not decoded.is_success:
                return decoded.propagate()
            entities.append(decoded.value)
        return Result.ok(entities)


class SqliteAppendOnlyRepository(Generic[T]):
    """`IAppendOnlyRepository` (audit entries, NFR-5): append, find, and redact for purge only."""

    def __init__(self, inner: SqliteRepository[T], writable: bool) -> None:
        self._inner = inner
        self._writable = writable

    async def append(self, entity: T) -> Result[None, ErrorDetail]:
        return await self._inner.add(entity) if self._writable else SqliteFailure.read_only()

    async def find(
        self, where: Filter, order_by: list[str] | None = None, limit: int | None = None, offset: int = 0
    ) -> Result[list[T], ErrorDetail]:
        return await self._inner.find(where, order_by, limit, offset)

    async def redact(self, ids: list[str]) -> Result[None, ErrorDetail]:
        """INV-8: replaces before/after with `{"purged": true}`. Used only by purge (Epic 13)."""
        if not self._writable:
            return SqliteFailure.read_only()
        for id in ids:
            current = await self._inner.get(id)
            if not current.is_success:
                return current.propagate()
            if current.value is not None:
                purged = {"purged": True}
                updated = await self._inner.update(
                    dataclasses.replace(current.value, before_json=purged, after_json=purged)  # type: ignore[type-var]
                )
                if not updated.is_success:
                    return updated.propagate()
        return Result.ok(None)


class SqliteSingleRowRepository(Generic[T]):
    """Settings (`ISettingsRepository`): one row, no id."""

    def __init__(self, table: SqliteTable, writable: bool) -> None:
        self._table = table
        self._writable = writable

    async def get(self) -> Result[T | None, ErrorDetail]:
        try:
            records = await self._table.session.fetch(self._table.select + " LIMIT 1", [])
        except SqliteStorageError:
            return SqliteFailure.storage()
        return self._table.decode(records[0]) if records else Result.ok(None)

    async def save(self, value: T) -> Result[None, ErrorDetail]:
        if not self._writable:
            return SqliteFailure.read_only()
        columns = ", ".join(SqliteDatabase.quote(c) for c in self._table.columns)
        marks = ", ".join("?" for _ in self._table.columns)
        try:
            await self._table.session.execute(f"DELETE FROM {self._table.name}", [])
            await self._table.session.execute(f"INSERT INTO {self._table.name} ({columns}) VALUES ({marks})",
                                              self._table.cells(value))
        except SqliteStorageError:
            return SqliteFailure.storage()
        self._table.mark_written()
        return Result.ok(None)


class SqliteMetaRepository(SqliteSingleRowRepository[Meta]):
    """`IMetaRepository`: returns the defaults when the store is new."""

    async def get(self) -> Result[Meta, ErrorDetail]:  # type: ignore[override]
        current = await super().get()
        if not current.is_success:
            return current.propagate()
        return Result.ok(current.value if current.value is not None else Meta())
