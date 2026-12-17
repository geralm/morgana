from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from app.shared.result import ErrorDetail, Result


@dataclass(frozen=True)
class BootstrapConfig:
    """Non-secret settings read from the environment at start (architecture.md §4).

    The store is created at setup, not here (DL-37).
    """

    data_dir: Path = Path("/app/data")
    files_dir: Path = Path("/app/files")
    keys_dir: Path = Path("/app/keys")       # the instance key, on its own volume (DL-162)
    log_level: str = "INFO"
    models_dir: Path | None = None   # docingest models (APP_MODELS_DIR); unset = document reading off (DL-54)
    feedback_url: str | None = None  # the team's feedback relay (APP_FEEDBACK_URL, DL-175); unset = feedback off
    web_dir: Path | None = None      # the built web app (APP_WEB_DIR), served by the backend itself in the desktop
                                     # build (DL-181); unset = a separate web server serves it (nginx in Compose)

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> Result["BootstrapConfig", ErrorDetail]:
        data_dir = Path(environ.get("APP_DATA_DIR", "/app/data"))
        return Result.ok(
            cls(
                data_dir=data_dir,
                files_dir=Path(environ.get("APP_FILES_DIR", "/app/files")),
                # Unset: `keys` beside the data folder (/app/keys in the image).
                keys_dir=Path(environ.get("APP_KEYS_DIR") or data_dir.parent / "keys"),
                log_level=environ.get("APP_LOG_LEVEL", "INFO").upper(),
                models_dir=Path(environ["APP_MODELS_DIR"]) if environ.get("APP_MODELS_DIR") else None,
                feedback_url=environ.get("APP_FEEDBACK_URL") or None,
                web_dir=Path(environ["APP_WEB_DIR"]) if environ.get("APP_WEB_DIR") else None,
            )
        )
