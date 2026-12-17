from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.application.review.cards.card_context import CardContext
from app.application.review.cards.card_message import CardValue
from app.application.review.cards.card_renderer import CardRenderer
from app.domain.models.document import Evidence
from app.domain.models.enums import ReviewKind
from app.domain.models.review import ReviewItem

if TYPE_CHECKING:
    from app.application.review.card_builder import CardBuilder


class ClassificationCard(CardRenderer):
    """FR-CLS-7, DL-76: options are categories, named as they are now (FR-CLS-1)."""

    kind = ReviewKind.CLASSIFICATION

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        t, subject = ctx.text, item.subject_json
        what = (self.phrases.product(subject.get("record_id"), ctx) if subject.get("record_type") == "item"
                else self.movement(item, ctx))
        card = self.extra(item, ctx)["classification"]
        if card["suggested_category_id"] is None:
            return t.t("classification.title", record=what), t.t("classification.choose")
        return t.t("classification.title", record=what), t.t(
            f"classification.{card['suggestion']}", category=self.phrases.category(card["suggested_category_id"], ctx))

    def option_label(self, candidate: dict[str, Any], ctx: CardContext) -> CardValue:
        return (self.phrases.category(candidate.get("category_id"), ctx) if candidate.get("category_id")
                else ctx.text.t("option.skip"))

    def shows(self, item: ReviewItem, evidence: Evidence) -> bool:
        """Only the product's own line."""
        return item.subject_json.get("record_type") != "item" or evidence.item_id == item.subject_json.get("record_id")

    def extra(self, item: ReviewItem, ctx: CardContext) -> dict[str, Any]:
        """What the batch view needs (FR-REV-6, DL-76): the text as read, to group and change each row."""
        s = item.subject_json
        suggested = s.get("suggested_category_id")
        if suggested not in ctx.categories or ctx.categories[suggested].lifecycle.value != "active":
            suggested = None   # deactivated since (DL-79): nothing pre-selected
        item_row = ctx.items.get(str(s.get("record_id")))
        text = (item_row.original_text if item_row is not None
                else self.phrases.known(s.get("movement_id"), ctx) if s.get("record_type") == "movement" else None)
        return {"classification": {
            "record_type": s.get("record_type"), "record_id": s.get("record_id"), "movement_id": s.get("movement_id"),
            "text": text, "suggested_category_id": suggested, "suggestion": s.get("suggestion") if suggested else None}}


class UnclearTypeCard(CardRenderer):
    """FR-EXT-5, DL-94: nothing is registered until the owner says."""

    kind = ReviewKind.UNCLEAR_TYPE

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        about = self.phrases.new_movement_text({**(item.subject_json.get("incoming") or {}), "type": "unclear"}, ctx)
        return ctx.text.t("unclear.title"), ctx.text.t("unclear.body", movement=about)


class AmbiguousReferenceCard(CardRenderer):
    """FR-MOV-3: which expense the new refund or reimbursement is for."""

    kind = ReviewKind.AMBIGUOUS_REFERENCE

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        about = self.phrases.new_movement_text(item.subject_json.get("incoming") or {}, ctx)
        return ctx.text.t("reference.title"), ctx.text.t("reference.body", movement=about)

    def option_label(self, candidate: dict[str, Any], ctx: CardContext) -> CardValue:
        if str(candidate.get("id")).startswith("link_"):
            return ctx.text.t("option.link_to", movement=self.phrases.known(candidate.get("movement_id"), ctx))
        return super().option_label(candidate, ctx)


class UncertainMatchCard(CardRenderer):
    """FR-DUP-4: same purchase as one of these?"""

    kind = ReviewKind.UNCERTAIN_MATCH

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        subject = item.subject_json
        lines = [ctx.text.t("uncertain.body",
                            movement=self.phrases.new_movement_text(subject.get("incoming") or {}, ctx))]
        lines += [ctx.text.t("bullet", text=self.phrases.known(c, ctx)) for c in subject.get("candidate_ids", [])]
        return ctx.text.t("uncertain.title"), ctx.text.join(lines, "\n")

    def option_label(self, candidate: dict[str, Any], ctx: CardContext) -> CardValue:
        if str(candidate.get("id")).startswith("same_"):
            return ctx.text.t("option.same_as", movement=self.phrases.known(candidate.get("movement_id"), ctx))
        return super().option_label(candidate, ctx)
