"""DL-160: "same purchase?" (FR-DUP-4) is asked only when the two can be one purchase. A typed entry against a
document: asked. Two documents: only from the same merchant with alike footprints (line counts at most 1 apart,
at least half of the shorter list's names in the other; no lines on either side is alike). Two typed entries:
never. The DL-64 window and the exact match (FR-DUP-3) are unchanged."""
from __future__ import annotations

import datetime as dt

import pytest

from app.domain.models.enums import MovementType
from app.domain.rules.movement_matcher import MatchKind, MatchSubject, MatchWindow, MovementMatcher
from app.shared.text_normalizer import TextNormalizer

DAY = dt.date(2026, 12, 1)
MATCHER = MovementMatcher(TextNormalizer(), MatchWindow(), 2)


def typed(amount: int = 1250, id: str | None = None) -> MatchSubject:
    return MatchSubject(MovementType.EXPENSE, amount, DAY, id=id)


def receipt(products: tuple[str, ...] = (), merchant: str | None = "bar pepe", amount: int = 1250,
            id: str | None = None) -> MatchSubject:
    return MatchSubject(MovementType.EXPENSE, amount, DAY + dt.timedelta(days=2), merchant, from_document=True,
                        id=id, products=products)


def test_two_typed_entries_are_never_asked() -> None:
    assert MATCHER.match(typed(1250), [typed(1200, id="old")]).kind is MatchKind.NEW


def test_the_exact_match_is_unchanged_for_typed_entries() -> None:
    assert MATCHER.match(typed(1200), [typed(1200, id="old")]).kind is MatchKind.EXACT


def test_a_typed_entry_against_a_document_is_asked() -> None:
    assert MATCHER.match(typed(1200), [receipt(id="old")]).kind is MatchKind.UNCERTAIN
    assert MATCHER.match(receipt(), [typed(1200, id="old")]).kind is MatchKind.UNCERTAIN


@pytest.mark.parametrize("new, old, kind", [
    ((), (), MatchKind.UNCERTAIN),                                        # no lines on either side: alike
    (("bread",), (), MatchKind.NEW),                                      # lines on one side only: not alike
    (("bread", "milk"), (), MatchKind.NEW),                               # counts 2 apart
    (("bread", "milk"), ("bread", "milk", "eggs"), MatchKind.UNCERTAIN),  # counts 1 apart, all shared
    (("bread", "milk"), ("bread", "milk", "eggs", "jam"), MatchKind.NEW), # counts 2 apart
    (("bread", "milk"), ("bread", "tea"), MatchKind.UNCERTAIN),           # exactly half shared
    (("bread", "milk", "eggs"), ("bread", "tea", "jam"), MatchKind.NEW),  # one of three: under half
])
def test_two_documents_are_asked_when_footprints_are_alike(new, old, kind) -> None:
    assert MATCHER.match(receipt(new), [receipt(old, amount=1200, id="old")]).kind is kind


@pytest.mark.parametrize("new_merchant, old_merchant", [("bar pepe", "cafe sol"), (None, "bar pepe"), ("bar pepe", None)])
def test_two_documents_need_the_same_merchant(new_merchant, old_merchant) -> None:
    old = receipt(merchant=old_merchant, amount=1200, id="old")
    assert MATCHER.match(receipt(merchant=new_merchant), [old]).kind is MatchKind.NEW


def test_the_window_still_bounds_the_question() -> None:
    far = MatchSubject(MovementType.EXPENSE, 1200, DAY - dt.timedelta(days=4), id="old", from_document=True)
    assert MATCHER.match(typed(1200), [far]).kind is MatchKind.NEW
