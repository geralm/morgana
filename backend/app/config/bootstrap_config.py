from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from app.domain.models.enums import PersistenceKind
from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass(frozen=True)
class BootstrapConfig:
    """Non-secret settings read from the environment at start (architecture.md §4).

    `persistence` lives here only until Epic 2 moves it into instance settings (DL-12).
    """

    data_dir: Path = Path("/app/data")
    files_dir: Path = Path("/app/files")
    persistence: PersistenceKind = PersistenceKind.CSV
    log_level: str = "INFO"

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> Result["BootstrapConfig", ErrorDetail]:
        raw = environ.get("APP_PERSISTENCE", PersistenceKind.CSV.value).strip().lower()
        try:
            persistence = PersistenceKind(raw)
        except ValueError:
            return Result.fail(
                ErrorType.VALIDATION_ERROR,
                ErrorDetail(code="invalid_input", message="APP_PERSISTENCE must be 'csv' or 'sqlite'."),
            )
        return Result.ok(
            cls(
                data_dir=Path(environ.get("APP_DATA_DIR", "/app/data")),
                files_dir=Path(environ.get("APP_FILES_DIR", "/app/files")),
                persistence=persistence,
                log_level=environ.get("APP_LOG_LEVEL", "INFO").upper(),
            )
        )
