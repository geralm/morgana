"""FR-REV-3: every kind of review card can be shown. Each `ReviewKind` has a renderer, and a card of each kind,
even one whose subject says nothing yet, renders with a title: a key of the card wording, which the frontend has
in both languages (DL-48, DL-171). A kind without a
renderer stops the builder from being built, so the app does not start with a card it cannot show."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.application.review.card_builder import CardBuilder, CardContext
from app.application.review.cards.card_key import CardKey
from app.application.review.cards.card_wording import CardWording
from app.domain.models.enums import ReviewKind
from app.domain.models.review import ReviewItem

NOW = datetime(2026, 12, 4, 10, tzinfo=timezone.utc)


@pytest.mark.parametrize("kind", list(ReviewKind))
def test_every_card_kind_renders(kind: ReviewKind) -> None:
    item = ReviewItem(id=f"card-{kind.value}", kind=kind, data_version=1, created_at=NOW, updated_at=NOW,
                      candidates_json=[{"id": "confirm", "label": "Keep as is", "operation": "none"}])
    card = CardBuilder().build(item, CardContext(text=CardWording("EUR")))

    assert card["kind"] == kind.value
    assert CardKey(card["title"]["key"])
    assert [o["id"] for o in card["options"]] == ["confirm"]


def test_a_kind_without_a_renderer_stops_the_builder(monkeypatch: pytest.MonkeyPatch) -> None:
    every = CardBuilder._RENDERERS
    monkeypatch.setattr(CardBuilder, "_RENDERERS", tuple(r for r in every if r.kind is not ReviewKind.DATE_CHECK))

    with pytest.raises(RuntimeError, match="date_check"):
        CardBuilder()
