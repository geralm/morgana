from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from app.application.review.cards.card_context import CardContext
from app.application.review.cards.card_message import CardValue
from app.application.review.cards.card_phrases import CardPhrases
from app.domain.models.document import Evidence
from app.domain.models.enums import ReviewKind
from app.domain.models.review import ReviewItem

if TYPE_CHECKING:
    from app.application.review.card_builder import CardBuilder


class CardRenderer:
    """What one kind of card says (FR-REV-3): its title and body, the label of each option, which evidence it
    shows. `CardBuilder` holds one renderer per `ReviewKind`; the defaults here suit most kinds."""

    kind: ClassVar[ReviewKind]
    decided_by_agent: ClassVar[bool] = False   # proposals: the agent wrote them (DL-101)

    def __init__(self, phrases: CardPhrases) -> None:
        self.phrases = phrases

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        raise NotImplementedError

    def option_label(self, candidate: dict[str, Any], ctx: CardContext) -> CardValue:
        """The standard label in the owner's language when there is one, else the candidate's own."""
        key = f"option.{candidate.get('id')}"
        return ctx.text.t(key) if ctx.text.has(key) else str(candidate.get("label", ""))

    def shows(self, item: ReviewItem, evidence: Evidence) -> bool:
        """Whether a piece of evidence of the records the card is about is shown on it."""
        return True

    def narrow(self, item: ReviewItem, found: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The evidence shown, once gathered."""
        return found

    def extra(self, item: ReviewItem, ctx: CardContext) -> dict[str, Any]:
        """Fields beyond the api.md §4 card shape."""
        return {}

    def movement(self, item: ReviewItem, ctx: CardContext) -> CardValue:
        """The stored movement the card is about."""
        return self.phrases.known(item.subject_json.get("movement_id"), ctx)
