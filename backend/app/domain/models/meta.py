from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class Meta:
    """Store-wide counters (data-schema.md §3 `meta`)."""

    data_version: int = 0      # +1 per committed operation group
    schema_version: int = 1
