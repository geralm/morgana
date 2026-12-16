"""One table engine for both persistence formats (DL-33).

A unit of work loads the tables it touches into memory, applies changes there,
and on commit hands the changed tables to a `TableStore` (CSV or SQLite), which
writes them in one step. Leaving without commit discards everything (NFR-3).
One process-wide `asyncio.Lock` serializes units of work (AD-13).
"""
from __future__ import annotations

import asyncio
import dataclasses
import functools
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from types import TracebackType
from typing import Any, Generic, Protocol, TypeVar

from app.adapters.persistence.table_registry import TABLES, TableSpec
from app.domain.models.filter import FieldCondition, Filter, FilterOp
from app.domain.models.meta import Meta
from app.domain.models.settings import Settings
from app.shared.dataclass_codec import DataclassCodec
from app.shared.result import ErrorDetail, ErrorType, Result

T = TypeVar("T")


class TableStoreError(Exception):
    """Raised by a `TableStore` for any I/O or database failure; turned into a Result here."""


@dataclass
class TableChange:
    """Changed rows of one table: the full table after the change, plus the delta."""

    spec: TableSpec
    rows: dict[str, dict[str, Any]]                   # key → plain row, whole table
    upserted: set[str] = field(default_factory=set)   # keys added or updated
    removed: set[str] = field(default_factory=set)    # keys physically removed (purge only)


class TableStore(Protocol):
    """A file format for tables. Called from a worker thread; raises `TableStoreError`."""

    def load(self, spec: TableSpec) -> dict[str, dict[str, Any]]:
        """All rows of a table as plain dicts, keyed by `id` (single-row tables: key "1")."""
        ...

    def save(self, changes: list[TableChange]) -> None:
        """Writes every change in one step (CSV: per file, best effort; SQLite: one transaction)."""
        ...


_SINGLE_ROW_KEY = "1"


class _Tables:
    """The in-memory copy of the tables one unit of work has touched."""

    def __init__(self, store: TableStore) -> None:
        self._store = store
        self.loaded: dict[str, TableChange] = {}
        self.dirty: set[str] = set()

    async def table(self, spec: TableSpec) -> TableChange:
        if spec.name not in self.loaded:
            rows = await asyncio.to_thread(self._store.load, spec)
            self.loaded[spec.name] = TableChange(spec=spec, rows=rows)
        return self.loaded[spec.name]


class _Failure:
    """Builds the failed Results this module returns (conventions.md §2 rule 3)."""

    @staticmethod
    def storage() -> Result[Any, ErrorDetail]:
        return Result.fail(ErrorType.DATABASE_ERROR, ErrorDetail("storage_failure", "The data store failed."))

    @staticmethod
    def read_only() -> Result[Any, ErrorDetail]:
        return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail("unexpected", "This unit of work is read-only."))


class _FilterMatcher:
    """Applies a domain `Filter` to plain rows (values compared in their stored form)."""

    def __init__(self, codec: DataclassCodec) -> None:
        self._codec = codec

    def matches(self, row: dict[str, Any], where: Filter) -> bool:
        return all(self._matches(row.get(c.field), c) for c in where.conditions)

    def _matches(self, actual: Any, condition: FieldCondition) -> bool:
        op = condition.op
        if op is FilterOp.IS_NULL:
            return actual is None
        if op is FilterOp.NOT_NULL:
            return actual is not None
        if op is FilterOp.IN:
            return actual in {self._plain(v) for v in condition.value}
        expected = self._plain(condition.value)
        if op is FilterOp.EQ:
            return actual == expected
        if op is FilterOp.NE:
            return actual != expected
        if actual is None or expected is None:
            return False
        if op is FilterOp.LT:
            return actual < expected
        if op is FilterOp.LE:
            return actual <= expected
        if op is FilterOp.GT:
            return actual > expected
        return actual >= expected  # GE

    def _plain(self, value: Any) -> Any:
        if isinstance(value, (Enum, date, datetime, Decimal)):
            return self._codec.to_plain(value)
        return value


class TableRepository(Generic[T]):
    """`IRepository` / `IReadRepository` over one table (ports.md)."""

    def __init__(self, tables: _Tables, spec: TableSpec, codec: DataclassCodec, writable: bool) -> None:
        self._tables = tables
        self._spec = spec
        self._codec = codec
        self._writable = writable
        self._matcher = _FilterMatcher(codec)

    async def get(self, id: str) -> Result[T | None, ErrorDetail]:
        loaded = await self._load()
        if not loaded.is_success:
            return loaded.propagate()
        row = loaded.value.rows.get(id)
        return Result.ok(None) if row is None else self._decode(row)

    async def find(
        self, where: Filter, order_by: list[str] | None = None, limit: int | None = None, offset: int = 0
    ) -> Result[list[T], ErrorDetail]:
        loaded = await self._load()
        if not loaded.is_success:
            return loaded.propagate()
        rows = [r for r in loaded.value.rows.values() if self._matcher.matches(r, where)]
        # Without an order, rows come back by id, so both stores answer identically (DL-25 parity).
        for key in reversed(order_by or ["id"]):
            name = key.lstrip("-")
            rows.sort(key=functools.partial(self._sort_key, name), reverse=key.startswith("-"))
        rows = rows[offset: None if limit is None else offset + limit]
        entities: list[T] = []
        for row in rows:
            decoded = self._decode(row)
            if not decoded.is_success:
                return decoded.propagate()
            entities.append(decoded.value)
        return Result.ok(entities)

    async def add(self, entity: T) -> Result[None, ErrorDetail]:
        return await self._write(entity, must_exist=False)

    async def update(self, entity: T) -> Result[None, ErrorDetail]:
        return await self._write(entity, must_exist=True)

    async def remove(self, id: str) -> Result[None, ErrorDetail]:
        """Physical delete: purge only (INV-8)."""
        if not self._writable:
            return _Failure.read_only()
        loaded = await self._load()
        if not loaded.is_success:
            return loaded.propagate()
        table = loaded.value
        if table.rows.pop(id, None) is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Record not found."))
        table.upserted.discard(id)
        table.removed.add(id)
        self._tables.dirty.add(self._spec.name)
        return Result.ok(None)

    async def _write(self, entity: T, must_exist: bool) -> Result[None, ErrorDetail]:
        if not self._writable:
            return _Failure.read_only()
        loaded = await self._load()
        if not loaded.is_success:
            return loaded.propagate()
        table = loaded.value
        row = self._codec.to_dict(entity)
        key = row["id"]
        exists = key in table.rows
        if must_exist and not exists:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Record not found."))
        if not must_exist and exists:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("already_exists", "A record with this id exists."))
        table.rows[key] = row
        table.upserted.add(key)
        table.removed.discard(key)
        self._tables.dirty.add(self._spec.name)
        return Result.ok(None)

    async def _load(self) -> Result[TableChange, ErrorDetail]:
        try:
            return Result.ok(await self._tables.table(self._spec))
        except TableStoreError:
            return _Failure.storage()

    def _decode(self, row: dict[str, Any]) -> Result[T, ErrorDetail]:
        decoded = self._codec.from_dict(self._spec.entity, row)
        return decoded if decoded.is_success else _Failure.storage()

    @staticmethod
    def _sort_key(name: str, row: dict[str, Any]) -> tuple[bool, Any]:
        value = row.get(name)
        return (value is None, value if value is not None else 0)


class AppendOnlyTableRepository(Generic[T]):
    """`IAppendOnlyRepository` (audit entries, NFR-5): append, find, and redact for purge only."""

    def __init__(self, inner: TableRepository[T], writable: bool) -> None:
        self._inner = inner
        self._writable = writable

    async def append(self, entity: T) -> Result[None, ErrorDetail]:
        return await self._inner.add(entity) if self._writable else _Failure.read_only()

    async def find(
        self, where: Filter, order_by: list[str] | None = None, limit: int | None = None, offset: int = 0
    ) -> Result[list[T], ErrorDetail]:
        return await self._inner.find(where, order_by, limit, offset)

    async def redact(self, ids: list[str]) -> Result[None, ErrorDetail]:
        """INV-8: replaces before/after with `{"purged": true}`. Used only by purge (Epic 13)."""
        if not self._writable:
            return _Failure.read_only()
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


class SingleRowRepository(Generic[T]):
    """Settings (`ISettingsRepository`) and meta (`IMetaRepository`): one row, no id."""

    def __init__(self, tables: _Tables, spec: TableSpec, codec: DataclassCodec, writable: bool) -> None:
        self._tables = tables
        self._spec = spec
        self._codec = codec
        self._writable = writable

    async def get(self) -> Result[T | None, ErrorDetail]:
        try:
            table = await self._tables.table(self._spec)
        except TableStoreError:
            return _Failure.storage()
        row = table.rows.get(_SINGLE_ROW_KEY)
        if row is None:
            return Result.ok(None)
        decoded = self._codec.from_dict(self._spec.entity, row)
        return decoded if decoded.is_success else _Failure.storage()

    async def save(self, value: T) -> Result[None, ErrorDetail]:
        if not self._writable:
            return _Failure.read_only()
        try:
            table = await self._tables.table(self._spec)
        except TableStoreError:
            return _Failure.storage()
        table.rows[_SINGLE_ROW_KEY] = self._codec.to_dict(value)
        table.upserted.add(_SINGLE_ROW_KEY)
        self._tables.dirty.add(self._spec.name)
        return Result.ok(None)


class MetaRepository(SingleRowRepository[Meta]):
    """`IMetaRepository`: returns the defaults when the store is new."""

    async def get(self) -> Result[Meta, ErrorDetail]:  # type: ignore[override]
        current = await super().get()
        if not current.is_success:
            return current.propagate()
        return Result.ok(current.value if current.value is not None else Meta())


class TableUnitOfWork:
    """`IUnitOfWork` and `IReadOnlyUnitOfWork` over a `TableStore` (ports.md, DL-33)."""

    def __init__(self, store: TableStore, lock: asyncio.Lock, codec: DataclassCodec, writable: bool) -> None:
        self._lock = lock
        self._writable = writable
        self._tables = _Tables(store)
        self._store = store
        self._committed = False
        for attribute, spec in TABLES.items():
            if spec.single_row:
                continue
            repository: TableRepository[Any] = TableRepository(self._tables, spec, codec, writable)
            value: Any = AppendOnlyTableRepository(repository, writable) if attribute == "audit" else repository
            setattr(self, attribute, value)
        self.settings: SingleRowRepository[Settings] = SingleRowRepository(
            self._tables, TABLES["settings"], codec, writable
        )
        self.meta = MetaRepository(self._tables, TABLES["meta"], codec, writable)

    async def __aenter__(self) -> "TableUnitOfWork":
        await self._lock.acquire()
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        # Uncommitted changes live only in memory: dropping them is the rollback.
        self._lock.release()

    async def commit(self) -> Result[int, ErrorDetail]:
        """Writes changed tables; increments `meta.data_version` when a financial table changed (ports.md, DL-41)."""
        if not self._writable:
            return _Failure.read_only()
        if self._committed:
            return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail("unexpected", "Already committed."))
        meta = await self.meta.get()
        if not meta.is_success:
            return meta.propagate()
        new_version = meta.value.data_version
        # Only financial tables advance the data version (DL-41): logins, usage and chat do not.
        if any(s.versioned and s.name in self._tables.dirty for s in TABLES.values() if s.name != "meta"):
            new_version += 1
            saved = await self.meta.save(dataclasses.replace(meta.value, data_version=new_version))
            if not saved.is_success:
                return saved.propagate()
        changes = [self._tables.loaded[s.name] for s in TABLES.values() if s.name in self._tables.dirty]
        try:
            await asyncio.to_thread(self._store.save, changes)
        except TableStoreError:
            return _Failure.storage()
        self._committed = True
        return Result.ok(new_version)


class TableUnitOfWorkFactory:
    """`IUnitOfWorkFactory` (DL-25): one lock for every unit of work of this process.

    Starts without a store; `open` gives it one once the instance's choice is known (DL-37).
    Asking for a unit of work before that is a programmer error: the setup gate prevents it.
    """

    def __init__(self, codec: DataclassCodec) -> None:
        self._codec = codec
        self._lock = asyncio.Lock()
        self._store: TableStore | None = None

    def open(self, store: TableStore) -> None:
        self._store = store

    def is_open(self) -> bool:
        return self._store is not None

    def close(self) -> None:
        """Account purge only (DL-152): forgets the store, so nothing reads or writes until setup opens one again."""
        self._store = None

    def begin(self) -> TableUnitOfWork:
        return TableUnitOfWork(self._require_store(), self._lock, self._codec, writable=True)

    def read(self) -> TableUnitOfWork:
        return TableUnitOfWork(self._require_store(), self._lock, self._codec, writable=False)

    def _require_store(self) -> TableStore:
        if self._store is None:
            raise RuntimeError("No store is open: the instance is not set up (DL-37).")
        return self._store
