from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class FilterOp(Enum):
    EQ = "eq"
    NE = "ne"
    IN = "in"
    LT = "lt"
    LE = "le"
    GT = "gt"
    GE = "ge"
    IS_NULL = "is_null"
    NOT_NULL = "not_null"


@dataclass(frozen=True)
class FieldCondition:
    """One condition on a stored field. `value` is a domain value (enum, date, int, str…)."""

    field: str
    op: FilterOp
    value: Any = None


@dataclass(frozen=True)
class Filter:
    """Conditions joined with AND; translated by each persistence adapter (ports.md)."""

    conditions: tuple[FieldCondition, ...] = field(default_factory=tuple)

    @classmethod
    def all(cls) -> "Filter":
        return cls(())

    @classmethod
    def where(cls, **equals: Any) -> "Filter":
        return cls(tuple(FieldCondition(name, FilterOp.EQ, value) for name, value in equals.items()))

    def and_(self, field_name: str, op: FilterOp, value: Any = None) -> "Filter":
        return Filter(self.conditions + (FieldCondition(field_name, op, value),))
