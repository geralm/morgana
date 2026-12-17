from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.domain.models.enums import MessageRole


@dataclass(frozen=True, kw_only=True)
class ConversationMessage:
    """One chat message (data-schema.md §3 `conversation_message`). Content is masked (INV-10)."""

    id: str
    role: MessageRole
    content: str
    document_ids_json: list[str] = field(default_factory=list)
    cards_json: list[str] = field(default_factory=list)
    attachments_json: list[dict[str, Any]] = field(default_factory=list)   # charts and export links (DL-83)
    created_at: datetime
    conversation_id: str | None = None   # DL-175; None only before a start adopts it into a conversation
    rating: int | None = None            # DL-178: 1 = helpful, -1 = not helpful; assistant replies only
    rating_reason: str | None = None     # DL-178: why not helpful (MessageRating.REASONS), optional


@dataclass(frozen=True, kw_only=True)
class Conversation:
    """A chat thread (DL-175). Its title is set once from its first message; the messages point to it."""

    id: str
    title: str | None = None
    created_at: datetime
    updated_at: datetime
