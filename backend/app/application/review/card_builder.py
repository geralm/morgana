from __future__ import annotations

from typing import Any

from app.application.review.cards.card_context import CardContext
from app.application.review.cards.card_message import CardValue, CardValues
from app.application.review.cards.card_phrases import CardPhrases
from app.application.review.cards.card_renderer import CardRenderer
from app.application.review.cards.check_cards import (
    DateCheckCard,
    ForeignCurrencyCard,
    PendingFieldCard,
    ProductDifferenceCard,
    TotalMismatchCard,
    ValueDifferenceCard,
)
from app.application.review.cards.proposal_cards import (
    AccountProposalCard,
    CategoryProposalCard,
    EquivalenceProposalCard,
    PlanStepInvalidatedCard,
    ProposedChangeCard,
)
from app.application.review.cards.question_cards import (
    AmbiguousReferenceCard,
    ClassificationCard,
    UncertainMatchCard,
    UnclearTypeCard,
)
from app.application.review.classify_option import ClassifyOption
from app.domain.models.enums import EvidenceKind, ReviewKind, ReviewStatus
from app.domain.models.review import ReviewItem

__all__ = ["CardBuilder", "CardContext"]


class CardBuilder:
    """Review item → card JSON in the api.md §4 shape (FR-REV-3). What it says travels as messages, which the frontend
    words in the owner's language (DL-48, DL-171).

    What a card says comes from the renderer of its kind (`cards/`); every `ReviewKind` must have one, or the
    builder refuses to be built (a programmer error, found at start). Extra fields beyond the contract:
    `created_at`, `message_id`, `resolution`.
    """

    _RENDERERS: tuple[type[CardRenderer], ...] = (
        ProposedChangeCard, AccountProposalCard, CategoryProposalCard, EquivalenceProposalCard, PlanStepInvalidatedCard,
        DateCheckCard, TotalMismatchCard, ForeignCurrencyCard, PendingFieldCard, ValueDifferenceCard,
        ProductDifferenceCard,
        ClassificationCard, UnclearTypeCard, AmbiguousReferenceCard, UncertainMatchCard,
    )

    def __init__(self) -> None:
        phrases = CardPhrases()
        self._renderers: dict[ReviewKind, CardRenderer] = {r.kind: r(phrases) for r in self._RENDERERS}
        missing = sorted(k.value for k in ReviewKind if k not in self._renderers)
        if missing:
            raise RuntimeError(f"Card kinds without a renderer: {', '.join(missing)}")
        self._phrases = phrases

    def build(self, item: ReviewItem, ctx: CardContext) -> dict[str, Any]:
        renderer = self._renderers[item.kind]
        title, body = self.wording(item, ctx)
        options = self.options(item, ctx)
        resolution = item.resolution_json or None
        if resolution and resolution.get("option_id"):
            chosen = next((o for o in options if o["id"] == resolution["option_id"]), None)
            other = ClassifyOption.chosen(str(resolution["option_id"]))
            label = (chosen["label"] if chosen else self._phrases.category(other, ctx) if other
                     else resolution["option_id"])
            resolution = {**resolution, "label": CardValues.json(label)}
        elif resolution and resolution.get("decision") == "values_given":   # DL-124
            resolution = {**resolution, "label": CardValues.json(ctx.text.t("pending_field.given"))}
        return {
            "id": item.id,
            "type": "proposed_change" if item.kind is ReviewKind.PROPOSED_CHANGE else "review",
            "kind": item.kind.value,
            "version": item.card_version,
            "status": item.status.value,
            "title": CardValues.json(title),
            "body": CardValues.json(body),
            "evidence": self._evidence(item, ctx),
            "options": [{**o, "label": CardValues.json(o["label"])} for o in options],
            # A confirmation card (DL-51) is answered with a tap; words would only confirm a confirmation.
            "allows_text_reply": item.status is ReviewStatus.OPEN and not self._is_confirmation(item),
            "batchable": item.batchable,
            # DL-101: a card the agent settled in Automatic shows it, and the owner may review it (pick another option)
            "decided_by": "agent" if renderer.decided_by_agent or self._agent_decided(item) else None,
            "revisable": self._agent_decided(item),
            "warning": None,
            "created_at": item.created_at,
            "message_id": item.message_id,
            "resolution": resolution,
            **self._extra(renderer, item, ctx),
        }

    def wording(self, item: ReviewItem, ctx: CardContext) -> tuple[CardValue, CardValue]:
        """Title and body, as messages (DL-171)."""
        return self._renderers[item.kind].wording(item, ctx, self)

    def options(self, item: ReviewItem, ctx: CardContext) -> list[dict[str, Any]]:
        renderer = self._renderers[item.kind]
        return [{"id": c.get("id"), "label": renderer.option_label(c, ctx), "primary": index == 0}
                for index, c in enumerate(item.candidates_json)]

    @staticmethod
    def _extra(renderer: CardRenderer, item: ReviewItem, ctx: CardContext) -> dict[str, Any]:
        """The renderer's extra fields; a classification card's text as read may be a movement's message."""
        extra = renderer.extra(item, ctx)
        if "classification" in extra and extra["classification"]["text"] is not None:
            extra["classification"]["text"] = CardValues.json(extra["classification"]["text"])
        return extra

    @staticmethod
    def _agent_decided(item: ReviewItem) -> bool:
        return item.status is ReviewStatus.RESOLVED and (item.resolution_json or {}).get("decided_by") == "agent"

    @staticmethod
    def _is_confirmation(item: ReviewItem) -> bool:
        return (item.proposed_operation_json or {}).get("command") == "resolve_review"

    def _evidence(self, item: ReviewItem, ctx: CardContext) -> list[dict[str, Any]]:
        renderer = self._renderers[item.kind]
        op = item.proposed_operation_json or {}
        found: list[dict[str, Any]] = []
        incoming = [item.subject_json["incoming"]] if item.subject_json.get("incoming") else []
        attached = [op["incoming"]] if op.get("command") == "attach_evidence" and op.get("incoming") else []
        for movement in [*op.get("movements", []), *incoming, *attached]:   # a proposed registration, or the new input
            for e in movement.get("evidence", []):
                found.append({"document_id": e.get("document_id"), "page": e.get("page"),
                              "source_text": e.get("source_text"), "thumbnail": e.get("kind") == "photo"})
        for record_id in item.subject_json.get("record_ids", []):     # records the card is about
            for e in ctx.evidence.get(record_id, []):
                if not renderer.shows(item, e):
                    continue
                found.append({"document_id": e.document_id, "page": e.page, "source_text": e.source_text,
                              "thumbnail": e.kind is EvidenceKind.PHOTO})   # a photo shows; a PDF opens at `page`
        if not found and item.message_id in ctx.documents:            # the message that led to it
            document = ctx.documents[item.message_id]
            found.append({"document_id": document.id, "page": None, "source_text": document.text,
                          "thumbnail": False})
        found = renderer.narrow(item, found)
        unique = {(e["document_id"], e["source_text"]): e for e in found}
        return list(unique.values())
