from __future__ import annotations

import asyncio

from pydantic import BaseModel, Field

from app.application.conversation.conversation_directory import ConversationDirectory
from app.domain.models.events import DomainEvent, EventType
from app.domain.rules.card_number_masker import CardNumberMasker
from app.ports.events import IEventBus
from app.ports.llm import ContentPart, IAgentLLMResolver
from app.shared.result import ErrorDetail, ErrorType, Result


class _Title(BaseModel):
    title: str = Field(max_length=200)


class ConversationTitler:
    """Names the current conversation from its first message (DL-175), once: a conversation that has a title keeps
    it. A short call to the agent model without tools, outside the turn's graph and after the reply, so the answer
    is never delayed. Without a provider, or when the call fails, the title is the message's first words.
    The model reads the masked text (INV-10); logs and events never carry it except the title event itself (AD-21).
    """

    MAX_LENGTH = 60
    FIRST_WORDS = 6
    TIMEOUT_SECONDS = 15

    def __init__(self, conversations: ConversationDirectory, agent_llm: IAgentLLMResolver, events: IEventBus,
                 masker: CardNumberMasker, instructions: str) -> None:
        self._conversations = conversations
        self._agent_llm = agent_llm
        self._events = events
        self._masker = masker
        self._instructions = instructions

    async def title_if_new(self, text: str) -> Result[str | None, ErrorDetail]:
        message = self._masker.mask(text).strip()
        if not message:
            return Result.ok(None)   # a message of files only: the next message with words names it
        current = await self._conversations.current()
        if not current.is_success:
            return current.propagate()
        if current.value.title:
            return Result.ok(None)
        title = await self._ask(message) or self._first_words(message)
        saved = await self._conversations.set_title(current.value, title)
        if not saved.is_success:
            return saved.propagate()
        await self._events.publish(DomainEvent(EventType.CONVERSATION_UPDATED,
                                               {"conversation_id": saved.value.id, "title": title}))
        return Result.ok(title)

    async def rename(self, title: str) -> Result[str, ErrorDetail]:
        """DL-184: the owner names the current conversation; the name is masked (INV-10) and at most 60 characters."""
        name = " ".join(self._masker.mask(title).split())[:self.MAX_LENGTH]
        if not name:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", "Write a name for the conversation.", {"fields": {"title": "required"}}))
        current = await self._conversations.current()
        if not current.is_success:
            return current.propagate()
        saved = await self._conversations.set_title(current.value, name)
        if not saved.is_success:
            return saved.propagate()
        await self._events.publish(DomainEvent(EventType.CONVERSATION_UPDATED,
                                               {"conversation_id": saved.value.id, "title": name}))
        return Result.ok(name)

    async def _ask(self, message: str) -> str | None:
        agent = await self._agent_llm.resolve()
        if not agent.is_success:
            return None
        try:
            answer = await asyncio.wait_for(
                agent.value.structured(self._instructions, [ContentPart(text=message)], _Title), self.TIMEOUT_SECONDS)
        except Exception:  # noqa: BLE001 — a title is a convenience: any failure falls back to the first words
            return None
        if not answer.is_success or not isinstance(answer.value, _Title):
            return None
        return self._clean(answer.value.title) or None

    def _first_words(self, message: str) -> str:
        words = message.split()
        title = " ".join(words[:self.FIRST_WORDS])
        return self._clean(title + ("…" if len(words) > self.FIRST_WORDS else ""))

    def _clean(self, title: str) -> str:
        line = " ".join(title.split()).strip(" \"'“”«».")
        return line if len(line) <= self.MAX_LENGTH else line[:self.MAX_LENGTH - 1].rstrip() + "…"
