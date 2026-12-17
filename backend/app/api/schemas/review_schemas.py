from __future__ import annotations

from app.api.schemas.api_model import ApiModel
from app.api.schemas.card_schemas import CardValueView, ReviewCard
from app.api.schemas.operation_schemas import OperationAnswer


class ReviewDecision(ApiModel):
    """A tap on a card: the operation it ran and the cards as they are now."""

    result: OperationAnswer
    cards: list[ReviewCard]


class DecisionOption(ApiModel):
    id: str
    label: CardValueView


class AgentDecisionCard(ApiModel):
    review_item_id: str
    version: int
    title: CardValueView
    body: CardValueView | None
    chosen: CardValueView | None
    options: list[DecisionOption]


class AgentDecision(ApiModel):
    """One decision the agent took on its own: one operation group, the unit of Review and Undo (DL-101, DL-106)."""

    group_id: str | None
    kind: str
    decided_at: str | None
    cards: list[AgentDecisionCard]


class AgentDecisionList(ApiModel):
    decisions: list[AgentDecision]


class PlanDecision(ApiModel):
    """A plan run in a mode (FR-MOD-2): its card, the mode, and the message that tells what ran (DL-114); or, for
    "refine" with no words, the card alone."""

    cards: list[ReviewCard]
    mode: str | None = None
    message_id: str | None = None
