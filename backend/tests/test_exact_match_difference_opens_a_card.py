"""DL-159, rule 15: an exact match (FR-DUP-3) never drops what the new input read. Values that differ from the
stored ones open one card listing both; product lines that differ open one card offering this document's. The
stored records do not change until the owner chooses, and the choice is undoable (FR-EDT-3)."""
from __future__ import annotations

import datetime as dt

from app.application.operations.commands.movements import NewEvidence, NewItem
from app.application.operations.commands.review import ResolveReviewCommand
from app.application.operations.commands.undo import UndoGroupCommand
from app.domain.models.enums import EvidenceKind, Lifecycle, ReviewKind, ValueStatus
from tests.conftest import TODAY, Harness

YESTERDAY = TODAY - dt.timedelta(days=1)


def _receipt(harness: Harness, document: str, day: dt.date, merchant: str, products: list[str]) -> None:
    evidence = [NewEvidence(document_id=harness.seed_document(document), kind=EvidenceKind.PHOTO, field="total",
                            source_text="12,00")]
    assert harness.register(harness.OWNER, 1200, day, merchant=merchant, merchant_status=ValueStatus.CONFIRMED,
                            evidence=evidence, items=[NewItem(original_text=p) for p in products]).is_success


def _card(harness: Harness, kind: ReviewKind):
    [card] = [r for r in harness.rows("review_items") if r.kind is kind]
    return card


def _choose(harness: Harness, card, option: str) -> str:
    result = harness.execute(ResolveReviewCommand(review_item_id=card.id, card_version=card.card_version,
                                                  option_id=option), harness.OWNER)
    assert result.is_success, result
    return result.value.group_id


def _products(harness: Harness) -> list[str]:
    return sorted(i.original_text for i in harness.rows("items") if i.lifecycle is Lifecycle.ACTIVE)


def test_differing_values_open_a_card_and_wait_for_the_owner(harness: Harness) -> None:
    assert harness.register(harness.OWNER, 1200, YESTERDAY, merchant="Bar Sol",
                            merchant_status=ValueStatus.CONFIRMED).is_success
    _receipt(harness, "photo", TODAY, "Bar Sol Centro", [])

    [movement] = harness.rows("movements")
    assert (movement.date, movement.merchant) == (YESTERDAY, "Bar Sol")   # nothing applied yet
    card = _card(harness, ReviewKind.VALUE_DIFFERENCE)
    assert card.subject_json["fields"] == [
        {"field": "date", "stored": YESTERDAY.isoformat(), "new": TODAY.isoformat()},
        {"field": "merchant", "stored": "Bar Sol", "new": "Bar Sol Centro"}]
    assert [c["id"] for c in card.candidates_json] == ["keep_stored", "use_new"]

    group = _choose(harness, card, "use_new")
    movement = harness.get("movements", movement.id)
    assert (movement.date, movement.merchant) == (TODAY, "Bar Sol Centro")
    assert movement.merchant_status is ValueStatus.USER_PROVIDED   # the owner's choice

    assert harness.execute(UndoGroupCommand(group_id=group), harness.OWNER).is_success
    movement = harness.get("movements", movement.id)
    assert (movement.date, movement.merchant) == (YESTERDAY, "Bar Sol")


def test_keeping_the_stored_values_changes_nothing(harness: Harness) -> None:
    assert harness.register(harness.OWNER, 1200, YESTERDAY, merchant="Bar Sol",
                            merchant_status=ValueStatus.CONFIRMED).is_success
    _receipt(harness, "photo", TODAY, "Bar Sol Centro", [])
    [before] = harness.rows("movements")

    _choose(harness, _card(harness, ReviewKind.VALUE_DIFFERENCE), "keep_stored")

    assert harness.get("movements", before.id) == before


def test_differing_products_open_a_card_to_replace_them(harness: Harness) -> None:
    _receipt(harness, "first", YESTERDAY, "Bar Sol", ["Bread", "Milk"])
    _receipt(harness, "second", TODAY, "Bar Sol", ["Bread", "Tea"])

    assert len(harness.rows("movements")) == 1
    assert _products(harness) == ["Bread", "Milk"]            # stored products stay
    card = _card(harness, ReviewKind.PRODUCT_DIFFERENCE)
    assert (card.subject_json["stored"], card.subject_json["new"]) == (["Bread", "Milk"], ["Bread", "Tea"])
    assert [c["id"] for c in card.candidates_json] == ["keep_products", "replace_products"]

    group = _choose(harness, card, "replace_products")
    assert _products(harness) == ["Bread", "Tea"]

    assert harness.execute(UndoGroupCommand(group_id=group), harness.OWNER).is_success
    assert _products(harness) == ["Bread", "Milk"]


def test_the_same_products_open_no_card(harness: Harness) -> None:
    _receipt(harness, "first", YESTERDAY, "Bar Sol", ["Bread", "Milk"])
    _receipt(harness, "second", TODAY, "Bar Sol", ["bread", "MILK"])

    assert not [r for r in harness.rows("review_items") if r.kind is ReviewKind.PRODUCT_DIFFERENCE]
