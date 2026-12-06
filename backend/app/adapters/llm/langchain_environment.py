from __future__ import annotations

import os


class LangChainEnvironment:
    """Keeps LangChain from sending traces anywhere (AD-21): LangSmith tracing off, its keys removed.

    Called once at startup, before any model is built. Local debug tracing is the only tracing.
    """

    OFF = {"LANGSMITH_TRACING": "false", "LANGCHAIN_TRACING_V2": "false", "LANGCHAIN_TRACING": "false"}
    REMOVED = ("LANGSMITH_API_KEY", "LANGCHAIN_API_KEY", "LANGSMITH_ENDPOINT", "LANGCHAIN_ENDPOINT")

    def lock_down(self) -> None:
        os.environ.update(self.OFF)
        for name in self.REMOVED:
            os.environ.pop(name, None)
