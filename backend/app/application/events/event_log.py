from __future__ import annotations

import asyncio
import contextlib
import secrets
from collections import deque
from dataclasses import dataclass

from app.domain.models.events import DomainEvent
from app.ports.events import IEventBus


@dataclass(frozen=True)
class LoggedEvent:
    """A domain event with its stream id `<boot>-<n>` (api.md §3)."""

    id: str
    event: DomainEvent


class EventLog:
    """Numbers every published event and keeps the last 100 for reconnecting clients (api.md §3, AD-15).

    Ids carry a per-start prefix, so a client that reconnects after a server restart is recognized
    and given everything still buffered. One subscription to the bus feeds every SSE stream.
    """

    REPLAY = 100

    def __init__(self, bus: IEventBus) -> None:
        self._bus = bus
        self._boot = secrets.token_hex(4)
        self._counter = 0
        self._buffer: deque[LoggedEvent] = deque(maxlen=self.REPLAY)
        self._changed = asyncio.Condition()
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        """Subscribes before anything is published (the bus only delivers to active subscribers)."""
        subscription = self._bus.subscribe()
        first = asyncio.ensure_future(subscription.__anext__())
        await asyncio.sleep(0)   # lets the subscription register its queue
        self._task = asyncio.create_task(self._pump(subscription, first))

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    def forget(self) -> None:
        """After the account purge (DL-152): no event of the deleted data is replayed to a reconnecting client."""
        self._buffer.clear()

    def after(self, last_id: str | None) -> list[LoggedEvent]:
        """Events newer than `last_id`; all buffered ones if it is unknown or from an earlier start."""
        events = list(self._buffer)
        if not last_id:
            return []
        boot, _, number = last_id.partition("-")
        if boot != self._boot or not number.isdigit():
            return events
        return [e for e in events if int(e.id.partition("-")[2]) > int(number)]

    async def wait_after(self, last_id: str | None, timeout: float) -> list[LoggedEvent]:
        """Waits up to `timeout` seconds for events newer than `last_id`."""
        async with self._changed:
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self._changed.wait_for(lambda: self._newer(last_id)), timeout)
        return [e for e in self._buffer if self._is_newer(e.id, last_id)]

    def latest_id(self) -> str | None:
        return self._buffer[-1].id if self._buffer else None

    async def _pump(self, subscription: object, first: asyncio.Future[DomainEvent]) -> None:
        event = await first
        while True:
            self._counter += 1
            async with self._changed:
                self._buffer.append(LoggedEvent(f"{self._boot}-{self._counter}", event))
                self._changed.notify_all()
            event = await subscription.__anext__()  # type: ignore[attr-defined]

    def _newer(self, last_id: str | None) -> bool:
        return bool(self._buffer) and self._is_newer(self._buffer[-1].id, last_id)

    def _is_newer(self, event_id: str, last_id: str | None) -> bool:
        if not last_id:
            return True
        boot, _, number = last_id.partition("-")
        if boot != self._boot or not number.isdigit():
            return True
        return int(event_id.partition("-")[2]) > int(number)
