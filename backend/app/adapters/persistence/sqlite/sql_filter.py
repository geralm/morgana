from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from app.adapters.persistence.sqlite.sqlite_database import SqliteDatabase
from app.domain.models.filter import FieldCondition, Filter, FilterOp
from app.shared.dataclass_codec import DataclassCodec


class SqlFilter:
    """A domain `Filter` and an `order_by` list as SQL for one table (ports.md).

    Values are compared in their stored form (enums by value, dates and timestamps as ISO text), and empty
    values follow Python's rules: `EQ None` matches empty, `NE x` matches empty, an order comparison never does.
    Ordering puts empty values last when ascending and first when descending; rows that tie keep the order they
    were created in (`rowid`).
    """

    def __init__(self, codec: DataclassCodec, columns: list[str]) -> None:
        self._codec = codec
        self._columns = set(columns)

    def where(self, where: Filter) -> tuple[str, list[Any]]:
        """`WHERE …` (or an empty string) and its parameters."""
        parts: list[str] = []
        params: list[Any] = []
        for condition in where.conditions:
            sql, values = self._condition(condition)
            parts.append(sql)
            params.extend(values)
        return (" WHERE " + " AND ".join(parts) if parts else ""), params

    def order(self, order_by: list[str] | None) -> str:
        """`ORDER BY …`: the given fields, then creation order; by `id` when no field is given."""
        if not order_by:
            return " ORDER BY " + SqliteDatabase.quote("id")
        terms: list[str] = []
        for key in order_by:
            column = self._column(key.lstrip("-"))
            direction = "DESC" if key.startswith("-") else "ASC"
            terms.append(f"({column} IS NULL) {direction}, {column} {direction}")
        return " ORDER BY " + ", ".join(terms) + ", rowid"

    def _condition(self, condition: FieldCondition) -> tuple[str, list[Any]]:
        column = self._column(condition.field)
        op = condition.op
        if op is FilterOp.IS_NULL:
            return f"{column} IS NULL", []
        if op is FilterOp.NOT_NULL:
            return f"{column} IS NOT NULL", []
        if op is FilterOp.IN:
            # One JSON parameter instead of one per value: no limit on the list's length.
            values = [self._plain(v) for v in condition.value]
            sql = f"{column} IN (SELECT value FROM json_each(?))"
            if None in values:
                sql = f"({sql} OR {column} IS NULL)"
            return sql, [json.dumps([v for v in values if v is not None])]
        expected = self._plain(condition.value)
        if op is FilterOp.EQ:
            return f"{column} IS ?", [expected]
        if op is FilterOp.NE:
            return f"{column} IS NOT ?", [expected]
        if expected is None:
            return "0", []
        symbol = {FilterOp.LT: "<", FilterOp.LE: "<=", FilterOp.GT: ">", FilterOp.GE: ">="}[op]
        return f"{column} {symbol} ?", [expected]

    def _column(self, name: str) -> str:
        if name not in self._columns:
            raise ValueError(f"Unknown field in a filter or order: {name}")   # a programmer error
        return SqliteDatabase.quote(name)

    def _plain(self, value: Any) -> Any:
        if isinstance(value, bool):
            return 1 if value else 0
        if isinstance(value, (Enum, date, datetime, Decimal)):
            return self._codec.to_plain(value)
        return value
