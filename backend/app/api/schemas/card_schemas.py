from __future__ import annotations

from typing import Literal, Union

from app.api.schemas.api_model import ApiModel
from app.application.review.cards.card_key import CardKey


class CardMessageView(ApiModel):
    """A text to show: a key of the frontend's card wording and its values (DL-171)."""

    key: CardKey
    values: dict[str, CardValueView]


class CardMoneyView(ApiModel):
    """An amount in minor units; `money` null reads as "amount missing"."""

    money: int | None
    currency: str


class CardDateView(ApiModel):
    """A day, `YYYY-MM-DD`."""

    date: str


class CardJoinView(ApiModel):
    """Values shown one after the other, `separator` between them."""

    join: list[CardValueView]
    separator: str


CardValueView = Union[str, int, CardMessageView, CardMoneyView, CardDateView, CardJoinView]
CardMessageView.model_rebuild()
CardJoinView.model_rebuild()


class CardEvidence(ApiModel):
    """A document behind a card: a photo shows as a thumbnail, a PDF opens at `page`."""

    document_id: str | None
    page: int | None
    source_text: str | None
    thumbnail: bool


class CardOption(ApiModel):
    id: str
    label: CardValueView
    primary: bool


class CardResolution(ApiModel):
    """How a card was closed (FR-REV-1); `label` is the chosen option's text."""

    decision: str
    option_id: str | None = None
    label: CardValueView | None = None
    decided_by: Literal["agent", "user"] | None = None
    group_id: str | None = None
    revised_from: str | None = None


class PlanStepOutcome(ApiModel):
    """What one plan step did once the plan ran (DL-114)."""

    step_id: str
    status: Literal["done", "invalidated", "skipped", "failed"]
    result: Literal["committed", "proposed", "no_change", "preview"] | None = None
    group_id: str | None = None
    review_item_ids: list[str] | None = None
    code: str | None = None
    because: list[str] | None = None


class PlanStepView(ApiModel):
    step_id: str
    description: str
    depends_on: list[str]
    outcome: PlanStepOutcome | None = None


class PlanView(ApiModel):
    """Plan cards only (FR-MOD-2)."""

    steps: list[PlanStepView]
    status: Literal["draft", "executed", "partially_executed", "rejected"]


class ClassificationView(ApiModel):
    """Classification cards only (FR-REV-6, DL-76): what the batch view groups and changes."""

    record_type: Literal["item", "movement"] | None
    record_id: str | None
    movement_id: str | None
    text: CardValueView | None
    suggested_category_id: str | None
    suggestion: Literal["hint", "merchant_hint", "agent"] | None


class ReviewCard(ApiModel):
    """A review card (api.md §4) as it is now: its version, status and options."""

    id: str
    type: Literal["proposed_change", "review", "plan"]
    kind: str
    version: int
    status: Literal["open", "resolved", "dismissed"]
    title: CardValueView
    body: CardValueView | None
    evidence: list[CardEvidence]
    options: list[CardOption]
    allows_text_reply: bool
    batchable: bool
    decided_by: Literal["agent"] | None
    revisable: bool
    warning: str | None
    created_at: str
    message_id: str | None
    resolution: CardResolution | None
    plan: PlanView | None = None
    classification: ClassificationView | None = None


class CardList(ApiModel):
    cards: list[ReviewCard]


