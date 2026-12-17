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
