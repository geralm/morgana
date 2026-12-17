from __future__ import annotations

import dataclasses
from datetime import datetime, timedelta
from typing import Any

from app.application.conversation.conversation_directory import ConversationDirectory
from app.domain.models.conversation import ConversationMessage
from app.domain.models.enums import MessageRole
from app.domain.models.filter import Filter, FilterOp
from app.domain.rules.card_number_masker import CardNumberMasker
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.result import ErrorDetail, Result


class ConversationStore:
    """Chat history (data-schema.md `conversation_message`, AD-16) of the current conversation (DL-175). Content is
    masked (INV-10).

    Written through the unit of work without audit entries (DL-41). Timestamps have one-second
    resolution, so each new message gets a time strictly after the previous one: the order of a
    question and its quick reply is never ambiguous (one worker, DL-34).
    """

    MAX_PAGE = 100

    def __init__(self, units: IUnitOfWorkFactory, masker: CardNumberMasker, clock: Clock,
                 conversations: ConversationDirectory) -> None:
        self._units = units
        self._conversations = conversations
        self._masker = masker
        self._clock = clock
        self._last: datetime | None = None

    async def add(self, message_id: str, role: MessageRole, text: str, document_ids: list[str] | None = None,
                  cards: list[str] | None = None,
                  attachments: list[dict[str, Any]] | None = None) -> Result[ConversationMessage, ErrorDetail]:
        conversation = await self._conversations.current()
        if not conversation.is_success:
            return conversation.propagate()
        async with self._units.begin() as uow:
            if self._last is None:
                latest = await uow.messages.find(Filter.all(), order_by=["-created_at"], limit=1)
                if not latest.is_success:
                    return latest.propagate()
                self._last = latest.value[0].created_at if latest.value else None
            at = self._clock.now()
            if self._last is not None and at <= self._last:
                at = self._last + timedelta(seconds=1)
            message = ConversationMessage(id=message_id, role=role, content=self._masker.mask(text),
                                          document_ids_json=document_ids or [], cards_json=cards or [],
                                          attachments_json=attachments or [], created_at=at,
                                          conversation_id=conversation.value.id)
            added = await uow.messages.add(message)
            if not added.is_success:
                return added.propagate()
            committed = await uow.commit()
            if not committed.is_success:
                return committed.propagate()
            self._last = at
        return Result.ok(message)

    async def add_transcript(self, message_id: str, transcript: str) -> Result[None, ErrorDetail]:
        """A voice note's transcript becomes what the owner's message says (FR-CAP-2), so the chat shows it and the
        conversation memory holds it like typed text. Typed text, if any, comes first. Already masked."""
        async with self._units.begin() as uow:
            found = await uow.messages.get(message_id)
            if not found.is_success or found.value is None:
                return found if not found.is_success else Result.ok(None)
            content = "\n".join(t for t in (found.value.content, transcript) if t)
            updated = await uow.messages.update(dataclasses.replace(found.value, content=content))
            committed = await uow.commit() if updated.is_success else updated
        return committed if not committed.is_success else Result.ok(None)

    async def get(self, message_id: str) -> Result[ConversationMessage | None, ErrorDetail]:
        async with self._units.read() as uow:
            return await uow.messages.get(message_id)

    async def rate(self, message_id: str, rating: int | None, reason: str | None
                   ) -> Result[ConversationMessage | None, ErrorDetail]:
        """DL-178: the owner's rating of a reply; None when the message does not exist."""
        async with self._units.begin() as uow:
            found = await uow.messages.get(message_id)
            if not found.is_success or found.value is None:
                return found
            rated = dataclasses.replace(found.value, rating=rating, rating_reason=reason)
            updated = await uow.messages.update(rated)
            committed = await uow.commit() if updated.is_success else updated
        return committed.propagate() if not committed.is_success else Result.ok(rated)

    async def attach_cards(self, holder_card_id: str, card_ids: list[str]) -> Result[str | None, ErrorDetail]:
        """DL-63: cards born from a tap go under the message that shows the tapped card, so the chat history
        keeps them with it. Returns that message's id, or None when no message shows the card."""
        async with self._units.begin() as uow:
            found = await uow.messages.find(Filter.all(), order_by=["-created_at"])
            if not found.is_success:
                return found.propagate()
            holder = next((m for m in found.value if holder_card_id in m.cards_json), None)
            if holder is None:
                return Result.ok(None)
            new = [i for i in card_ids if i not in holder.cards_json]
            if not new:
                return Result.ok(holder.id)
            updated = await uow.messages.update(dataclasses.replace(holder, cards_json=[*holder.cards_json, *new]))
            if not updated.is_success:
                return updated.propagate()
            committed = await uow.commit()
            if not committed.is_success:
                return committed.propagate()
        return Result.ok(holder.id)

    async def page(self, before: datetime | None = None, limit: int = 30) -> Result[list[ConversationMessage], ErrorDetail]:
        """Newest first, older than `before` (for scrolling back)."""
        conversation = await self._conversations.current()
        if not conversation.is_success:
            return conversation.propagate()
        where = Filter.where(conversation_id=conversation.value.id)
        if before is not None:
            where = where.and_("created_at", FilterOp.LT, before)
        async with self._units.read() as uow:
            return await uow.messages.find(where, order_by=["-created_at"], limit=max(1, min(limit, self.MAX_PAGE)))

    async def recent(self, limit: int) -> Result[list[ConversationMessage], ErrorDetail]:
        """Oldest first: the last `limit` messages, for the assistant's memory."""
        found = await self.page(None, limit)
        return found if not found.is_success else Result.ok(list(reversed(found.value)))
