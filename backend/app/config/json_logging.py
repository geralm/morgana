from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any


class JsonLogFormatter(logging.Formatter):
    """One JSON object per line (architecture.md §7, AD-21).

    Fields: `at`, `level`, `logger`, `event` (the message) plus any `extra={"fields": {...}}`.
    For an exception only its type is written: messages and tracebacks can carry content.
    """

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "at": datetime.fromtimestamp(record.created, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "event": record.getMessage(),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            entry.update(fields)
        if record.exc_info and record.exc_info[0] is not None:
            entry["exception"] = record.exc_info[0].__name__
        return json.dumps(entry, ensure_ascii=False, default=str)


class LoggingSetup:
    """Routes the app's and uvicorn's loggers to one JSON handler on stdout."""

    # Loggers that would otherwise use their own text format.
    _SERVER_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")
    # Chatty client libraries: warnings only (their INFO lines add nothing useful).
    _QUIET_LOGGERS = ("httpx", "httpcore", "openai", "anthropic")

    def configure(self, level: str) -> None:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonLogFormatter())
        root = logging.getLogger()
        root.handlers = [handler]
        root.setLevel(level)
        for name in self._SERVER_LOGGERS:
            server_logger = logging.getLogger(name)
            server_logger.handlers = []
            server_logger.propagate = True
        for name in self._QUIET_LOGGERS:
            logging.getLogger(name).setLevel(logging.WARNING)
