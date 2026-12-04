from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar


@dataclass(frozen=True, kw_only=True)
class BulkCommand:
    """Several commands as one operation group with one impact summary (FR-EDT-6)."""

    name: ClassVar[str] = "bulk"
    label: str
    commands: list[Any]   # any other command except bulk
