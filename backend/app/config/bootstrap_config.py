from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from app.shared.result import ErrorDetail, Result


@dataclass(frozen=True)
class BootstrapConfig:
    """Non-secret settings read from the environment at start (architecture.md §4).

    The store (CSV or SQLite) is chosen at setup, not here (DL-37).
    """

    data_dir: Path = Path("/app/data")
    files_dir: Path = Path("/app/files")
    log_level: str = "INFO"

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> Result["BootstrapConfig", ErrorDetail]:
        return Result.ok(
            cls(
                data_dir=Path(environ.get("APP_DATA_DIR", "/app/data")),
                files_dir=Path(environ.get("APP_FILES_DIR", "/app/files")),
                log_level=environ.get("APP_LOG_LEVEL", "INFO").upper(),
            )
        )
