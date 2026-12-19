from __future__ import annotations

from typing import Any, Literal

from app.api.schemas.api_model import ApiModel
from app.api.schemas.card_schemas import ReviewCard


class AttachedFile(ApiModel):
    """A photo, PDF or voice note sent with a message; its original is at `/api/documents/{id}/file`."""

    id: str
    filename: str
    mime_type: str
    kind: Literal["photo", "pdf", "voice", "text"]
    kept: bool
    size_bytes: int | None   # DL-184: shown on the chat's file card


class ChatMessage(ApiModel):
    """One chat message with its cards as they are now. Attachments (charts, exports, reports) are stored with the
    reply as the tools wrote them, so they stay open maps."""

    id: str
    role: Literal["user", "assistant"]
    content: str
    document_ids: list[str]
    files: list[AttachedFile]
    cards: list[ReviewCard]
    attachments: list[dict[str, Any]]
    created_at: str
    rating: int | None = None          # DL-178
    rating_reason: str | None = None


class MessageList(ApiModel):
    messages: list[ChatMessage]


class AcceptedMessage(ApiModel):
    """202: the message is stored; the reply streams as events (api.md §3)."""

    message_id: str
    reply_id: str
    document_ids: list[str]


class AcceptedReply(ApiModel):
    """202: a reply is on its way (a plan refined in words, an input retried)."""

    message_id: str
    reply_id: str


class ReminderMessage(ApiModel):
    id: str
    role: Literal["assistant"]
    content: str
    document_ids: list[str]
    cards: list[ReviewCard]
    created_at: str


class ReminderAnswer(ApiModel):
    """`POST /api/review-items/remind`: the reminder written now, or none (not due)."""

    message: ReminderMessage | None


class RatingView(ApiModel):
    """DL-178: a reply's rating after it changed."""

    id: str
    rating: int | None
    rating_reason: str | None
