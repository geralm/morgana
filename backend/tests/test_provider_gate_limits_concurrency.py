"""DL-138, FR-ERR-2: at most two provider calls run at once and the others wait; a provider call that fails surfaces
as ProviderCallFailed, saying whether trying later can succeed (a timeout can, a refused key cannot)."""
from __future__ import annotations

import asyncio
from typing import Any

import pytest

from app.adapters.llm.provider_gate import GatedRunnable, ProviderGate
from app.ports.llm import ProviderCallFailed


class StandInCall:
    """A provider call that takes a moment and records how many run together."""

    def __init__(self) -> None:
        self.running = 0
        self.most = 0
        self.done = 0

    async def ainvoke(self, value: Any, config: Any = None, **kwargs: Any) -> str:
        self.running += 1
        self.most = max(self.most, self.running)
        await asyncio.sleep(0.05)
        self.running -= 1
        self.done += 1
        return "ok"


class Failing:
    def __init__(self, error: Exception) -> None:
        self.error = error

    async def ainvoke(self, value: Any, config: Any = None, **kwargs: Any) -> str:
        raise self.error


class AuthenticationError(Exception):
    """Named like the providers' own error for a refused key."""


def test_provider_gate_limits_concurrency() -> None:
    async def run() -> StandInCall:
        call = StandInCall()
        gated = GatedRunnable(call, ProviderGate())
        answers = await asyncio.gather(*(gated.ainvoke("hi") for _ in range(5)))
        assert answers == ["ok"] * 5
        return call
    call = asyncio.run(run())
    assert call.done == 5 and call.most == ProviderGate.SLOTS == 2


@pytest.mark.parametrize(("error", "retryable"), [(TimeoutError(), True), (AuthenticationError(), False)])
def test_failed_call_says_if_retrying_can_help(error: Exception, retryable: bool) -> None:
    gated = GatedRunnable(Failing(error), ProviderGate())
    with pytest.raises(ProviderCallFailed) as failed:
        asyncio.run(gated.ainvoke("hi"))
    assert failed.value.retryable is retryable
