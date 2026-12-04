from __future__ import annotations

from dataclasses import dataclass

from app.application.conversation.message_service import TurnFacts
from app.application.operations.context import Context
from app.domain.models.enums import Actor, TriggerType


@dataclass(frozen=True)
class TurnContext:
    """One assistant turn: the message being answered, its document (evidence) and the turn facts."""

    message_id: str
    document_id: str
    text: str            # the user's message, masked
    facts: TurnFacts

    def operation_context(self) -> Context:
        """Every tool write is an agent write triggered by this message (audit: actor, trigger)."""
        return Context(Actor.AGENT, TriggerType.MESSAGE, self.message_id)
