from __future__ import annotations

from typing import TYPE_CHECKING

from app.application.review.cards.card_context import CardContext
from app.application.review.cards.card_message import CardValue
from app.application.review.cards.card_renderer import CardRenderer
from app.domain.models.enums import ReviewKind
from app.domain.models.review import ReviewItem

if TYPE_CHECKING:
    from app.application.review.card_builder import CardBuilder


class AccountProposalCard(CardRenderer):
    kind = ReviewKind.ACCOUNT_PROPOSAL
    decided_by_agent = True

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        t, op = ctx.text, item.proposed_operation_json or {}
        return (t.t("account.title", name=str(op.get("account_name", ""))),
                t.t("account.body", kind=t.t(f"kind.{op.get('kind', 'other')}")))


class CategoryProposalCard(CardRenderer):
    """FR-CLS-2."""

    kind = ReviewKind.CATEGORY_PROPOSAL
    decided_by_agent = True

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        t, op = ctx.text, item.proposed_operation_json or {}
        key = "category.title.tag" if op.get("kind") == "tag" else "category.title"
        parent = ctx.categories.get(str(op.get("parent_id")))
        body = t.t("category.body.under", parent=parent.name) if parent is not None else t.t("category.body")
        return t.t(key, name=str(op.get("category_name", ""))), body


class EquivalenceProposalCard(CardRenderer):
    """FR-CLS-9."""

    kind = ReviewKind.EQUIVALENCE_PROPOSAL
    decided_by_agent = True

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        t, op = ctx.text, item.proposed_operation_json or {}
        texts = t.join([t.quote(str(x)) for x in op.get("item_texts") or []], ", ")
        return t.t("equivalence.title", name=str(op.get("group_name", ""))), t.t("equivalence.body", texts=texts)


class PlanStepInvalidatedCard(CardRenderer):
    """FR-MOD-3, DL-111."""

    kind = ReviewKind.PLAN_STEP_INVALIDATED

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        t, op = ctx.text, item.proposed_operation_json or {}
        lines = [t.t("planstep.body", step=str(item.subject_json.get("description", "")))]
        return t.t("planstep.title"), t.join(lines + self.phrases.describe(op, ctx), "\n")


class ProposedChangeCard(CardRenderer):
    kind = ReviewKind.PROPOSED_CHANGE
    decided_by_agent = True

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        t, op = ctx.text, item.proposed_operation_json or {}
        if op.get("command") == "resolve_review":
            target = ctx.review_items.get(str(op.get("review_item_id")))
            if target is not None:
                target_title, target_body = cards.wording(target, ctx)
                option = next((o["label"] for o in cards.options(target, ctx) if o["id"] == op.get("option_id")),
                              str(op.get("option_id")))
                what = target_body if target.kind is ReviewKind.PROPOSED_CHANGE else target_title
                return t.t("resolution.title"), t.t("resolution.body", card=what or target_title, option=option)
        lines = self.phrases.describe(op, ctx)
        if item.subject_json.get("reason") == "VAL-2":   # DL-8: over the expense's amount
            lines.append(t.t("val2.reason"))
        return t.t("proposed.title"), t.join(lines, "\n") if lines else t.t("proposed.body.unknown")
