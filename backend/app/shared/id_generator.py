from __future__ import annotations

import uuid
from typing import Protocol


class IdGenerator(Protocol):
    """Produces record ids (data-schema.md §1: UUID v4 strings)."""

    def new_id(self) -> str: ...


class UuidIdGenerator:
    """Random UUID v4 ids."""

    def new_id(self) -> str:
        return str(uuid.uuid4())


class SequentialIdGenerator:
    """Predictable UUID-shaped ids (`00000000-0000-4000-8000-000000000001`, …).

    Used by the CSV/SQLite parity run (DL-25) so two runs produce identical records.
    """

    def __init__(self, start: int = 1) -> None:
        self._next = start

    def new_id(self) -> str:
        value = self._next
        self._next += 1
        return f"00000000-0000-4000-8000-{value:012d}"
