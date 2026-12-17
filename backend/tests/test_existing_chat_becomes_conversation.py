"""DL-175: messages stored before conversations existed (or restored from an older backup) join the current
conversation at the first read, so the chat history reads exactly as before, and no second conversation appears."""
from __future__ import annotations

import datetime as dt

from app.domain.models.conversation import ConversationMessage
from app.domain.models.enums import MessageRole
from tests.conftest import Harness

AT = dt.datetime(2026, 11, 1, 9, 0, tzinfo=dt.timezone.utc)


def test_existing_chat_becomes_conversation(harness: Harness) -> None:
    async def store_old_messages() -> None:
        async with harness.container.unit_of_work_factory.begin() as uow:
            for i, (role, text) in enumerate(((MessageRole.USER, "lunch 12"), (MessageRole.ASSISTANT, "Saved."))):
                await uow.messages.add(ConversationMessage(id=f"old-{i}", role=role, content=text,
                                                           created_at=AT + dt.timedelta(seconds=i)))
            await uow.commit()
    harness.sync(store_old_messages())

    page = harness.sync(harness.container.conversation.page()).value
    again = harness.sync(harness.container.conversation.page()).value

    assert [m.content for m in page] == ["Saved.", "lunch 12"] and page == again
    [conversation] = harness.rows("conversations")
    assert {m.conversation_id for m in harness.rows("messages")} == {conversation.id}
