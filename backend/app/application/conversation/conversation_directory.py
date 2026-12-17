from __future__ import annotations

import dataclasses

from app.domain.models.conversation import Conversation
from app.domain.models.filter import Filter
from app.ports.persistence import IUnitOfWork, IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.id_generator import IdGenerator
from app.shared.result import ErrorDetail, Result


class ConversationDirectory:
    """The conversations (DL-175). Today the chat is one thread, the latest conversation; the planned threads list
    (+ New, switch, delete) adds to this class. Written without audit, as chat history is (DL-41).

    Messages stored before conversations existed, or restored from an older backup, have no conversation: the first
    read adopts them into the current one, so the chat history reads exactly as before.
    """

    def __init__(self, units: IUnitOfWorkFactory, clock: Clock, ids: IdGenerator) -> None:
        self._units = units
        self._clock = clock
        self._ids = ids

    async def current(self) -> Result[Conversation, ErrorDetail]:
        async with self._units.begin() as uow:
            found = await uow.conversations.find(Filter.all(), order_by=["-created_at"], limit=1)
            if not found.is_success:
                return found.propagate()
            conversation = found.value[0] if found.value else None
            if conversation is None:
                now = self._clock.now()
                conversation = Conversation(id=self._ids.new_id(), created_at=now, updated_at=now)
                added = await uow.conversations.add(conversation)
                if not added.is_success:
                    return added.propagate()
            adopted = await self._adopt(uow, conversation.id)
            if not adopted.is_success:
                return adopted.propagate()
            if found.value and not adopted.value:
                return Result.ok(conversation)   # nothing written
            committed = await uow.commit()
        return committed if not committed.is_success else Result.ok(conversation)

    async def set_title(self, conversation: Conversation, title: str) -> Result[Conversation, ErrorDetail]:
        titled = dataclasses.replace(conversation, title=title, updated_at=self._clock.now())
        async with self._units.begin() as uow:
            updated = await uow.conversations.update(titled)
            committed = await uow.commit() if updated.is_success else updated
        return committed if not committed.is_success else Result.ok(titled)

    @staticmethod
    async def _adopt(uow: IUnitOfWork, conversation_id: str) -> Result[int, ErrorDetail]:
        orphans = await uow.messages.find(Filter.where(conversation_id=None))
        if not orphans.is_success:
            return orphans.propagate()
        for message in orphans.value:
            updated = await uow.messages.update(dataclasses.replace(message, conversation_id=conversation_id))
            if not updated.is_success:
                return updated.propagate()
        return Result.ok(len(orphans.value))
