from __future__ import annotations

from datetime import datetime, timedelta

from app.domain.models.conversation import ConversationMessage
from app.domain.models.enums import MessageRole
from app.domain.models.filter import Filter, FilterOp
from app.domain.rules.card_number_masker import CardNumberMasker
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.result import ErrorDetail, Result


class ConversationStore:
    """Chat history (data-schema.md `conversation_message`, AD-16). Content is masked (INV-10).

    Written through the unit of work without audit entries (DL-41). Timestamps have one-second
    resolution, so each new message gets a time strictly after the previous one: the order of a
    question and its quick reply is never ambiguous (one worker, DL-34).
    """

    MAX_PAGE = 100

    def __init__(self, units: IUnitOfWorkFactory, masker: CardNumberMasker, clock: Clock) -> None:
        self._units = units
        self._masker = masker
        self._clock = clock
        self._last: datetime | None = None

    async def add(self, message_id: str, role: MessageRole, text: str, document_ids: list[str] | None = None,
                  cards: list[str] | None = None) -> Result[ConversationMessage, ErrorDetail]:
        async with self._units.begin() as uow:
            if self._last is None:
                latest = await uow.messages.find(Filter.all(), order_by=["-created_at"], limit=1)
                if not latest.is_success:
                    return latest
                self._last = latest.value[0].created_at if latest.value else None
            at = self._clock.now()
            if self._last is not None and at <= self._last:
                at = self._last + timedelta(seconds=1)
            message = ConversationMessage(id=message_id, role=role, content=self._masker.mask(text),
                                          document_ids_json=document_ids or [], cards_json=cards or [],
                                          created_at=at)
            added = await uow.messages.add(message)
            if not added.is_success:
                return added
            committed = await uow.commit()
            if not committed.is_success:
                return committed
            self._last = at
        return Result.ok(message)

    async def page(self, before: datetime | None = None, limit: int = 30) -> Result[list[ConversationMessage], ErrorDetail]:
        """Newest first, older than `before` (for scrolling back)."""
        where = Filter.all() if before is None else Filter.all().and_("created_at", FilterOp.LT, before)
        async with self._units.read() as uow:
            return await uow.messages.find(where, order_by=["-created_at"], limit=max(1, min(limit, self.MAX_PAGE)))

    async def recent(self, limit: int) -> Result[list[ConversationMessage], ErrorDetail]:
        """Oldest first: the last `limit` messages, for the assistant's memory."""
        found = await self.page(None, limit)
        return found if not found.is_success else Result.ok(list(reversed(found.value)))
