"""Event bus port (ports.md §Events). In-process: one owner, one worker."""
from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Protocol

from app.domain.models.events import DomainEvent
from app.shared.result import ErrorDetail, Result


class IEventBus(Protocol):
    async def publish(self, event: DomainEvent) -> Result[None, ErrorDetail]: ...

    def subscribe(self) -> AsyncIterator[DomainEvent]: ...
