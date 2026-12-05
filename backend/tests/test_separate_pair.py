"""A pair the owner called separate is never matched again, in either direction (FR-DUP-3, DL-65, DL-72)."""
from __future__ import annotations

import datetime as dt

from app.domain.models.enums import MovementType
from app.domain.rules.movement_matcher import MatchKind, MatchSubject, MatchWindow, MovementMatcher
from app.shared.text_normalizer import TextNormalizer


def test_separate_registration_is_not_matched_or_asked(harness):
    lunch = harness.register(harness.OWNER, 1200).value.created_ids[0]
    second = harness.register(harness.OWNER, 1200, separate_override=True, separate_from=[lunch])

    assert second.value.status.value == "committed" and not second.value.review_item_ids
    assert len(harness.rows("movements")) == 2
    stored = harness.get("movements", second.value.created_ids[0])
    assert stored.separate_override and stored.separate_from_json == [lunch]


def test_matcher_skips_the_pair_both_ways():
    matcher = MovementMatcher(TextNormalizer(), MatchWindow(), exponent=2)
    day = dt.date(2026, 12, 4)
    def s(id, separate=()):
        return MatchSubject(type=MovementType.EXPENSE, amount_minor=1200, date=day, id=id, separate_from=frozenset(separate))
    assert matcher.match(s(None, ["a"]), [s("a")]).kind is MatchKind.NEW
    assert matcher.match(s("b"), [s("a", ["b"])]).kind is MatchKind.NEW
