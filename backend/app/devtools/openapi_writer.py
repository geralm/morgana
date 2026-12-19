from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from app.shared.result import ErrorDetail, ErrorType, Result


class OpenApiWriter:
    """Writes the API schema the frontend types are generated from (DL-171): `python -m app.devtools openapi <path>`.

    The app is built on temporary folders, so live data is never opened. The running app serves no schema.
    """

    def schema(self) -> dict[str, object]:
        app = self.app()
        return get_openapi(title=app.title, version=app.version, routes=app.routes)

    def app(self) -> FastAPI:
        """The app with every route, built on folders deleted before it returns: for its routes only."""
        with tempfile.TemporaryDirectory() as folder:
            previous = {k: os.environ.get(k) for k in ("APP_DATA_DIR", "APP_FILES_DIR", "APP_KEYS_DIR")}
            os.environ.update({"APP_DATA_DIR": f"{folder}/data", "APP_FILES_DIR": f"{folder}/files",
                               "APP_KEYS_DIR": f"{folder}/keys"})
            Path(f"{folder}/data").mkdir()
            try:
                from app.main import create_app
                app = create_app()
                app.state.container.platform.single_process_guard.release()   # before the folder is deleted
                return app
            finally:
                for key, value in previous.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value

    def write(self, path: Path) -> Result[int, ErrorDetail]:
        """Sorted keys and a final newline, so the same API always gives the same file. The number of paths written."""
        schema = self.schema()
        try:
            path.write_text(json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
        except OSError as error:
            return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail("write_failed", type(error).__name__))
        paths = schema.get("paths")
        return Result.ok(len(paths) if isinstance(paths, dict) else 0)
