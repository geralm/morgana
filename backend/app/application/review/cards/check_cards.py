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


class DateCheckCard(CardRenderer):
    """VAL-3, DL-6."""

    kind = ReviewKind.DATE_CHECK

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        reason = "too_old" if item.subject_json.get("reason") == "too_old" else "future"
        return ctx.text.t("date_check.title"), ctx.text.t(f"date_check.{reason}", movement=self.movement(item, ctx))


class TotalMismatchCard(CardRenderer):
    """VAL-4: only the figures that must add up are shown."""

    kind = ReviewKind.TOTAL_MISMATCH
    _SUMS = frozenset({"total", "line_total", "receipt_discount", "discount", "*"})

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        return ctx.text.t("total_mismatch.title"), ctx.text.t("total_mismatch.body", movement=self.movement(item, ctx))

    def shows(self, item: ReviewItem, evidence: Evidence) -> bool:
        return evidence.field in self._SUMS


class ForeignCurrencyCard(CardRenderer):
    """FR-EXT-7: the printed total is shown."""

    kind = ReviewKind.FOREIGN_CURRENCY

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        subject = item.subject_json
        return ctx.text.t("foreign.title"), ctx.text.t("foreign.body", movement=self.movement(item, ctx),
                                                       printed=str(subject.get("printed") or "?"),
                                                       currency=str(subject.get("currency") or "?"))

    def shows(self, item: ReviewItem, evidence: Evidence) -> bool:
        return evidence.field == "total"


class PendingFieldCard(CardRenderer):
    """FR-EXT-4: the values that could not be read; only their printed lines are shown."""

    kind = ReviewKind.PENDING_FIELD

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        t = ctx.text
        lines = [t.t("pending_field.body", movement=self.movement(item, ctx))]
        for f in item.subject_json.get("fields", []):
            name = t.field(str(f.get("field")))
            if f.get("position"):
                name = t.t("pending_field.item", position=str(f["position"]), field=name)
            lines.append(t.t("bullet", text=t.t("pending_field.line", field=name, printed=str(f.get("printed") or "—"))))
        return t.t("pending_field.title"), t.join(lines, "\n")

    def option_label(self, candidate: dict[str, Any], ctx: CardContext) -> CardValue:
        if candidate.get("id") == "use_sent_day":   # DL-161: the day, pre-filled
            return ctx.text.t("option.use_sent_day", date=ctx.text.date(str(candidate.get("date"))))
        return super().option_label(candidate, ctx)

    def narrow(self, item: ReviewItem, found: list[dict[str, Any]]) -> list[dict[str, Any]]:
        printed = {f.get("printed") for f in item.subject_json.get("fields", []) if f.get("printed")}
        return [e for e in found if e["source_text"] in printed]


class ValueDifferenceCard(CardRenderer):
    """DL-159: an exact match read values other than the stored ones; both are shown."""

    kind = ReviewKind.VALUE_DIFFERENCE

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        t = ctx.text
        lines = [t.t("value_difference.body", movement=self.movement(item, ctx))]
        for f in item.subject_json.get("fields", []):
            name = str(f.get("field"))
            lines.append(t.t("bullet", text=t.t("value_difference.line", field=t.field(name),
                                                stored=self._value(name, f.get("stored"), ctx),
                                                new=self._value(name, f.get("new"), ctx))))
        return t.t("value_difference.title"), t.join(lines, "\n")

    @staticmethod
    def _value(name: str, value: Any, ctx: CardContext) -> CardValue:
        if value is None:
            return "—"
        if name == "amount_minor":
            return ctx.text.money(int(value))
        if name == "date":
            return ctx.text.date(str(value))
        if name == "account_id":
            account = ctx.accounts.get(str(value))
            return account.name if account is not None else "—"
        return str(value)


class ProductDifferenceCard(CardRenderer):
    """DL-159: an exact match read other product lines; the stored ones stay until the owner replaces them."""

    kind = ReviewKind.PRODUCT_DIFFERENCE

    def wording(self, item: ReviewItem, ctx: CardContext, cards: CardBuilder) -> tuple[CardValue, CardValue]:
        s = item.subject_json
        return ctx.text.t("product_difference.title"), ctx.text.t(
            "product_difference.body", movement=self.movement(item, ctx),
            stored=", ".join(s.get("stored", [])) or "—", new=", ".join(s.get("new", [])) or "—")
