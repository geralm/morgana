from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.application.conversation.message_service import TurnFacts
from app.agents.tools.turn_outputs import TurnOutputs
from app.application.operations.context import Context
from app.domain.models.enums import Actor, EvidenceKind, TriggerType


@dataclass(frozen=True)
class TurnContext:
    """One assistant turn: the message being answered, its document (evidence) and the turn facts."""

    message_id: str
    document_id: str | None   # the text's document (evidence); None for a message with files only
    text: str            # the user's message, masked
    facts: TurnFacts
    answering: str | None = None   # id of the open card the message answers in words (FR-REV-4)
    documents: tuple[dict[str, Any], ...] = ()   # ingestion facts for the files of this message (DL-59)
    outputs: TurnOutputs = field(default_factory=TurnOutputs, compare=False)   # results and attachments (DL-83)
    evidence_kind: EvidenceKind = EvidenceKind.MESSAGE   # `transcript` when the turn's text is a voice note (FR-CAP-2)
    answers_plan: bool = False   # `answering` is a draft plan, to revise with submit_plan (DL-110)

    def operation_context(self) -> Context:
        """Every tool write is an agent write triggered by this message (audit: actor, trigger)."""
        return Context(Actor.AGENT, TriggerType.MESSAGE, self.message_id)
