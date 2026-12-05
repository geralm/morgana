from __future__ import annotations

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from app.domain.models.conversation import ConversationMessage
from app.domain.models.enums import MessageRole


class ConversationMemory:
    """Chat history → model messages: the last `TURNS` messages (agents.md §3 "Memory", AD-16).

    A running summary for long chats is not needed yet; history is read from the repository only.
    """

    TURNS = 20

    FILES_ONLY = "(The owner sent files without text.)"

    def messages(self, history: list[ConversationMessage], current_message_id: str) -> list[BaseMessage]:
        earlier = [m for m in history if m.id != current_message_id][-self.TURNS:]
        return [HumanMessage(content=m.content or self.FILES_ONLY) if m.role is MessageRole.USER
                else AIMessage(content=m.content) for m in earlier]
