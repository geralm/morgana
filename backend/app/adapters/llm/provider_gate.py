from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any


class ProviderGate:
    """At most `SLOTS` AI provider calls at once across the app (DL-138); the others wait for a free slot
    instead of failing. Also holds the per-call limits every provider client uses (DL-137): `TIMEOUT_SECONDS`
    per try and `MAX_RETRIES` more tries (the SDKs wait out rate limits, honouring the provider's retry-after)."""

    SLOTS = 2
    TIMEOUT_SECONDS = 180
    MAX_RETRIES = 2

    def __init__(self) -> None:
        self._slots = asyncio.Semaphore(self.SLOTS)

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[None]:
        async with self._slots:
            yield


class GatedChatModel:
    """The agent's chat model for LangGraph, with every call taking a gate slot. Only `bind_tools` is used."""

    def __init__(self, model: Any, gate: ProviderGate) -> None:
        self._model = model
        self._gate = gate

    def bind_tools(self, tools: Any, **kwargs: Any) -> GatedRunnable:
        return GatedRunnable(self._model.bind_tools(tools, **kwargs), self._gate)


class GatedRunnable:
    """A bound model whose `ainvoke` waits for a gate slot. Callbacks (streaming, usage) pass through as before."""

    def __init__(self, runnable: Any, gate: ProviderGate) -> None:
        self._runnable = runnable
        self._gate = gate

    async def ainvoke(self, value: Any, config: Any = None, **kwargs: Any) -> Any:
        async with self._gate.slot():
            return await self._runnable.ainvoke(value, config, **kwargs)
