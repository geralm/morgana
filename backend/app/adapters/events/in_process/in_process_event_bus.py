from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from app.domain.models.events import DomainEvent
from app.shared.result import ErrorDetail, Result


class InProcessEventBus:
    """`IEventBus` for one process (ports.md §Events, AD-15).

    Each subscriber gets its own queue. A subscriber that falls more than
    `QUEUE_SIZE` events behind loses the oldest ones; the SSE stream (Epic 2)
    replays from its own buffer.
    """

    QUEUE_SIZE = 1000

    def __init__(self) -> None:
        self._queues: set[asyncio.Queue[DomainEvent]] = set()

    async def publish(self, event: DomainEvent) -> Result[None, ErrorDetail]:
        for queue in list(self._queues):
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(event)
        return Result.ok(None)

    async def subscribe(self) -> AsyncIterator[DomainEvent]:
        queue: asyncio.Queue[DomainEvent] = asyncio.Queue(maxsize=self.QUEUE_SIZE)
        self._queues.add(queue)
        try:
            while True:
                yield await queue.get()
        finally:
            self._queues.discard(queue)
