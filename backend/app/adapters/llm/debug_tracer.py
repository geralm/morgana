from __future__ import annotations

import asyncio
import json
import logging
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from app.shared.clock import Clock
from app.shared.id_generator import IdGenerator

_logger = logging.getLogger("app.llm")


class DebugTracer:
    """Local debug traces of prompts and replies (architecture.md §7, AD-21).

    Writes only while tracing is switched on (`until` in the future), to `<data>/traces/`, readable
    by `app` only. When tracing is off or expired, every trace is deleted (`purge_if_inactive`).
    Traces are included in permanent deletion (Epic 13) by living under `data`.
    """

    def __init__(self, directory: Path, clock: Clock, ids: IdGenerator) -> None:
        self._directory = directory
        self._clock = clock
        self._ids = ids

    def active(self, until: datetime | None) -> bool:
        return until is not None and until > self._clock.now()

    async def write(self, until: datetime | None, kind: str, payload: dict[str, Any]) -> None:
        if not self.active(until):
            return
        now = self._clock.now()
        path = self._directory / now.strftime("%Y-%m-%d") / f"{now.strftime('%H%M%S')}-{kind}-{self._ids.new_id()}.json"
        try:
            await asyncio.to_thread(self._write, path, {"at": now.isoformat(), "kind": kind, **payload})
        except OSError:
            _logger.warning("trace_not_written")

    async def purge_if_inactive(self, until: datetime | None) -> None:
        if self.active(until) or not self._directory.exists():
            return
        await asyncio.to_thread(shutil.rmtree, self._directory, True)
        _logger.info("traces_deleted")

    @staticmethod
    def _write(path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, default=str), encoding="utf-8")
