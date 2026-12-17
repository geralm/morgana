"""DL-171: the committed `openapi.json`, which the frontend types are generated from, is the app's schema as it is
now. When it fails, run `python -m app.devtools openapi openapi.json`, then `pnpm gen:api` in the frontend."""
from __future__ import annotations

import json
from pathlib import Path

from app.devtools.openapi_writer import OpenApiWriter


def test_openapi_schema_is_current() -> None:
    committed = json.loads((Path(__file__).parents[1] / "openapi.json").read_text(encoding="utf-8"))
    assert committed == OpenApiWriter().schema()
