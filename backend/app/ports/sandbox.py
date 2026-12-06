"""Sandbox port (ports.md, architecture.md §6, AD-14, DL-128): generated Python over tables the query engine built."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Protocol


class SandboxError(Enum):
    """Why a run gave no result. `detail` on the result says more (the module refused, the code's exception)."""

    IMPORT_REFUSED = "import_refused"   # an import outside the allowlist, refused before running (A21)
    TIMEOUT = "timeout"                 # CPU or wall-clock limit reached
    MEMORY = "memory"                   # memory limit reached
    CODE_ERROR = "code_error"           # the code raised, was blocked, or printed something other than one JSON value
    UNAVAILABLE = "unavailable"         # the sandbox process could not be started


@dataclass(frozen=True)
class SandboxLimits:
    """DL-129: fixed in code, not editable in the app."""

    cpu_seconds: int = 10
    memory_bytes: int = 512 * 1024 * 1024
    wall_seconds: float = 20.0
    file_size_bytes: int = 10 * 1024 * 1024     # largest file the code may write in its work directory
    stdout_bytes: int = 10 * 1024               # stdout kept for the caller (ports.md: truncated to 10 kB)
    result_bytes: int = 1024 * 1024             # largest JSON result accepted


@dataclass(frozen=True)
class SandboxResult:
    ok: bool
    result: Any | None          # the JSON value the code printed
    stdout: str                 # truncated
    error: SandboxError | None = None
    detail: str | None = None   # e.g. "requests", "ZeroDivisionError: division by zero"; never logged (AD-21)


class ISandbox(Protocol):
    async def run(self, code: str, tables: dict[str, list[dict[str, Any]]],
                  limits: SandboxLimits | None = None) -> SandboxResult: ...
