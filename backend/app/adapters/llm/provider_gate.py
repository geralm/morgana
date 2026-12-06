from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from app.ports.llm import ProviderCallFailed


class ProviderGate:
    """At most `SLOTS` AI provider calls at once across the app (DL-138); the others wait for a free slot
    instead of failing. Also holds the per-call limits every provider client uses (DL-137): `TIMEOUT_SECONDS`
    per try and `MAX_RETRIES` more tries (the SDKs wait out rate limits, honouring the provider's retry-after)."""

    SLOTS = 2
    TIMEOUT_SECONDS = 180
    MAX_RETRIES = 2

    RETRYABLE = frozenset({"APITimeoutError", "APIConnectionError", "RateLimitError", "InternalServerError",
                           "OverloadedError", "ServiceUnavailableError", "TimeoutException", "TimeoutError",
                           "ConnectError", "ReadTimeout", "ConnectTimeout", "RemoteProtocolError"})

    def __init__(self) -> None:
        self._slots = asyncio.Semaphore(self.SLOTS)

    @classmethod
    def retryable(cls, error: BaseException) -> bool:
        """The provider did not answer (timeout, rate limit, connection, server error): trying later can succeed."""
        return any(c.__name__ in cls.RETRYABLE for c in type(error).__mro__)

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
    """A bound model whose `ainvoke` waits for a gate slot. Callbacks (streaming, usage) pass through as before; a
    provider error leaves as `ProviderCallFailed`, never as the library's exception (rule 14)."""

    def __init__(self, runnable: Any, gate: ProviderGate) -> None:
        self._runnable = runnable
        self._gate = gate

    async def ainvoke(self, value: Any, config: Any = None, **kwargs: Any) -> Any:
        async with self._gate.slot():
            try:
                return await self._runnable.ainvoke(value, config, **kwargs)
            except Exception as error:   # noqa: BLE001 — no library exception crosses the port
                raise ProviderCallFailed(ProviderGate.retryable(error)) from error
