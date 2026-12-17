from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class EventType(Enum):
    """SSE event types (api.md §3)."""
    TOKEN = "token"
    MESSAGE_DONE = "message_done"
    PROGRESS = "progress"
    ACTIVITY = "activity"   # DL-175: a step key while a reply is prepared
    CONVERSATION_UPDATED = "conversation_updated"   # DL-175: the title was set
    CARD_CREATED = "card_created"
    CARD_UPDATED = "card_updated"
    CARD_OUTDATED = "card_outdated"
    RECORD_CHANGED = "record_changed"
    REVIEW_COUNT_CHANGED = "review_count_changed"
    REPORT_READY = "report_ready"
    ERROR = "error"


@dataclass(frozen=True)
class DomainEvent:
    """An event published to the event bus and streamed over SSE to the owner (DL-25).

    Only `token` carries content (the reply being streamed). Events are never logged (AD-21).
    """

    type: EventType
    data: dict[str, Any] = field(default_factory=dict)
