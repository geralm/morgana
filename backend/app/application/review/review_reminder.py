from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.application.conversation.conversation_store import ConversationStore
from app.application.operations.commands.review import RecordReviewReminderCommand
from app.application.operations.context import Context
from app.application.operations.operations_service import OperationsService
from app.application.review.card_text import CardText
from app.domain.models.enums import Actor, MessageRole, ReviewStatus, TriggerType
from app.domain.models.events import DomainEvent, EventType
from app.domain.models.filter import Filter, FilterOp
from app.ports.events import IEventBus
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.currency_catalog import CurrencyCatalog
from app.shared.id_generator import IdGenerator
from app.shared.result import ErrorDetail, Result


@dataclass(frozen=True)
class Reminder:
    message_id: str
    content: str
    count: int
    created_at: datetime


class ReviewReminder:
    """FR-REV-7, DL-50: when the chat opens, one assistant message if open review items are older than
    7 days and no reminder was given in the last 24 hours. The count comes from a query (rule 2).
    One at a time, so two windows opening together give one reminder."""

    OLDER_THAN = timedelta(days=7)
    QUIET_FOR = timedelta(hours=24)

    def __init__(self, units: IUnitOfWorkFactory, operations: OperationsService, store: ConversationStore,
                 events: IEventBus, clock: Clock, ids: IdGenerator, currencies: CurrencyCatalog) -> None:
        self._units = units
        self._operations = operations
        self._store = store
        self._events = events
        self._clock = clock
        self._ids = ids
        self._currencies = currencies
        self._lock = asyncio.Lock()

    async def remind_if_due(self) -> Result[Reminder | None, ErrorDetail]:
        async with self._lock:
            now = self._clock.now()
            async with self._units.read() as uow:
                settings = await uow.settings.get()
                if not settings.is_success:
                    return settings.propagate()
                s = settings.value
                if s is None or (s.last_review_reminder_at is not None
                                 and now - s.last_review_reminder_at < self.QUIET_FOR):
                    return Result.ok(None)
                old = await uow.review_items.find(Filter.where(status=ReviewStatus.OPEN)
                                                  .and_("created_at", FilterOp.LT, now - self.OLDER_THAN))
            if not old.is_success:
                return old.propagate()
            count = len(old.value)
            if count == 0:
                return Result.ok(None)
            recorded = await self._operations.execute(RecordReviewReminderCommand(),
                                                      Context(Actor.SYSTEM, TriggerType.REVIEW))
            if not recorded.is_success:
                return recorded.propagate()
            text = CardText(s.language, s.home_currency, self._currencies)
            content = text.t("reminder.one" if count == 1 else "reminder.many", count=str(count))
            stored = await self._store.add(self._ids.new_id(), MessageRole.ASSISTANT, content)
            if not stored.is_success:
                return stored.propagate()
            await self._events.publish(DomainEvent(EventType.MESSAGE_DONE, {"message_id": stored.value.id, "cards": []}))
            return Result.ok(Reminder(stored.value.id, stored.value.content, count, stored.value.created_at))
