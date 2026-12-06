from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable

from app.application.conversation.conversation_store import ConversationStore
from app.application.conversation.message_service import AcceptedMessage
from app.application.ingestion.document_files import DocumentFiles
from app.application.ingestion.incoming_file import IncomingFile
from app.application.operations.commands.intake import EndUnprocessedRetriesCommand, MarkUnprocessedRetriedCommand
from app.application.operations.context import Context
from app.application.operations.operations_service import OperationsService
from app.application.review.card_text import CardText
from app.domain.models.document import UnprocessedItem
from app.domain.models.enums import Actor, MessageRole, TriggerType, UnprocessedStatus
from app.domain.models.events import DomainEvent, EventType
from app.domain.models.filter import Filter
from app.domain.rules.retry_schedule import RetrySchedule
from app.ports.events import IEventBus
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.currency_catalog import CurrencyCatalog
from app.shared.id_generator import IdGenerator

_logger = logging.getLogger("app.retry")


class ProviderRetryWorker:
    """DL-139–141: retries the inputs the AI provider did not answer, in the background, one at a time.

    Every `INTERVAL_SECONDS` it takes the open `provider_unavailable` items whose next try is due. A file is read
    again from its stored original, as a resend would be (DL-93), but with no new chat message; a kept message is
    answered again. Within 24 hours of the first failure the turn runs quietly (a new failure reschedules the input
    and posts nothing). After that the assistant says once that it could not be processed, and the item waits for
    the owner's Retry or Dismiss. A dismissed or retried item is not open, so it is not picked."""

    INTERVAL_SECONDS = 30

    def __init__(self, units: IUnitOfWorkFactory, operations: OperationsService, files: DocumentFiles,
                 store: ConversationStore, events: IEventBus, clock: Clock, ids: IdGenerator,
                 retry_turn: Callable[[AcceptedMessage], Awaitable[None]], store_open: Callable[[], bool]) -> None:
        self._units = units
        self._operations = operations
        self._files = files
        self._store = store
        self._events = events
        self._clock = clock
        self._ids = ids
        self._retry_turn = retry_turn
        self._store_open = store_open
        self._task: asyncio.Task[None] | None = None
        self._system = Context(Actor.SYSTEM, TriggerType.SYSTEM)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    async def _loop(self) -> None:
        while True:
            if self._store_open():
                try:
                    await self.run_due()
                except Exception as error:   # noqa: BLE001 — the loop must survive one bad tick
                    _logger.warning("retry_tick_failed", extra={"fields": {"error_type": type(error).__name__}})
            await asyncio.sleep(self.INTERVAL_SECONDS)

    async def run_due(self) -> int:
        """Handles every item due now; returns how many."""
        now = self._clock.now()
        async with self._units.read() as uow:
            found = await uow.unprocessed.find(Filter.where(reason_code=RetrySchedule.CODE,
                                                            status=UnprocessedStatus.OPEN))
        due = sorted((i for i in (found.value if found.is_success else [])
                      if i.next_retry_at is not None and i.next_retry_at <= now), key=lambda i: i.next_retry_at)
        for item in due:
            if RetrySchedule().expired(item.first_failed_at or item.created_at, now):
                await self._give_up(item)
            else:
                await self._retry(item)
        return len(due)

    async def _retry(self, item: UnprocessedItem) -> None:
        async with self._units.read() as uow:
            document = (await uow.documents.get(item.document_id)).value
        if document is None:
            return await self._give_up(item)
        if document.storage_key:   # a file: read again from the original, with no new chat message
            original = await self._files.original(document.id)
            if not original.is_success:
                return await self._give_up(item)
            file = IncomingFile(self._ids.new_id(), original.value.filename, original.value.mime_type,
                                original.value.data)
            accepted = AcceptedMessage(self._ids.new_id(), self._ids.new_id(), None, "", None, (file,))
        else:                      # a kept message: answered again, as the same message
            await self._operations.execute(MarkUnprocessedRetriedCommand(document_id=document.id), self._system)
            accepted = AcceptedMessage(document.message_id or self._ids.new_id(), self._ids.new_id(), document.id,
                                       document.text or "")
        _logger.info("retry_started", extra={"fields": {"attempt": item.attempts + 1, "file": bool(document.storage_key)}})
        await self._retry_turn(accepted)

    async def _give_up(self, item: UnprocessedItem) -> None:
        async with self._units.read() as uow:
            document = (await uow.documents.get(item.document_id)).value
            settings = (await uow.settings.get()).value
        text = CardText(settings.language if settings else "en", settings.home_currency if settings else "EUR",
                        CurrencyCatalog())
        if document is not None and document.storage_key is None and document.text:
            content = text.t("retry.gave_up.message", name=document.text[:60])
        else:
            content = text.t("retry.gave_up.file", name=(document.filename if document else None) or "A file")
        ended = await self._operations.execute(EndUnprocessedRetriesCommand(unprocessed_id=item.id), self._system)
        if not ended.is_success:
            return
        stored = await self._store.add(self._ids.new_id(), MessageRole.ASSISTANT, content)
        if stored.is_success:
            await self._events.publish(DomainEvent(EventType.MESSAGE_DONE, {"message_id": stored.value.id, "cards": []}))
        _logger.info("retry_ended", extra={"fields": {"attempts": item.attempts}})
