from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.domain.models.enums import MessageRole


@dataclass(frozen=True, kw_only=True)
class ConversationMessage:
    """One chat message (data-schema.md §3 `conversation_message`). Content is masked (INV-10)."""

    id: str
    role: MessageRole
    content: str
    document_ids_json: list[str] = field(default_factory=list)
    cards_json: list[str] = field(default_factory=list)
    created_at: datetime
