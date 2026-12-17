from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CustomResult:
    """What a custom calculation printed (FR-ANA-3), kept for the turn so it can be charted (DL-171): the value as
    the sandbox printed it, the input rows left out for unread values, and the data version it was read at."""

    result: Any
    left_out: int
    data_version: int
