"""Matching rules at their limits (operations.md §4, DL-64, DL-68, DL-72): the thresholds are constants and
easy to break by accident."""
from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import pytest

from app.application.matching.registration_matcher import RegistrationMatcher
from app.application.operations.commands.movements import NewEvidence, NewMovement
from app.domain.models.enums import DocumentKind, EvidenceKind, MovementType, ValueStatus
from app.domain.rules.movement_matcher import MatchKind, MatchSubject, MatchWindow, MovementMatcher
from app.shared.currency_catalog import CurrencyCatalog
from app.shared.text_normalizer import TextNormalizer

DAY = dt.date(2026, 12, 4)
MATCHER = MovementMatcher(TextNormalizer(), MatchWindow(), exponent=2)


def subject(amount: int, days: int = 0, id: str | None = None, **extra) -> MatchSubject:
    return MatchSubject(type=MovementType.EXPENSE, amount_minor=amount, date=DAY + dt.timedelta(days=days), id=id, **extra)


@pytest.mark.parametrize("days, kind", [(0, MatchKind.EXACT), (1, MatchKind.EXACT), (2, MatchKind.UNCERTAIN),
                                        (3, MatchKind.UNCERTAIN), (4, MatchKind.NEW)])
def test_same_amount_by_day_distance(days, kind):
    assert MATCHER.match(subject(1200, days), [subject(1200, id="old", from_document=True)]).kind is kind


@pytest.mark.parametrize("old, new, kind", [
    (1200, 1400, MatchKind.UNCERTAIN),   # 2.00 floor: exactly 2.00 apart
    (1200, 1401, MatchKind.NEW),         # 2.01 apart
    (5000, 5500, MatchKind.UNCERTAIN),   # 10% of 55.00 = 5.50 ≥ 5.00 apart
    (5000, 5600, MatchKind.NEW),         # 10% of 56.00 = 5.60 < 6.00 apart
])
def test_amount_tolerance(old, new, kind):
    assert MATCHER.match(subject(new), [subject(old, id="old", from_document=True)]).kind is kind


def test_same_receipt_content_only_between_documents():
    old = subject(1200, id="old", merchant="BAR SOL", from_document=True)
    assert MATCHER.match(subject(1200, merchant="Bar Sol", from_document=True), [old]).kind is MatchKind.DUPLICATE
    assert MATCHER.match(subject(1200, merchant="Bar Sol"), [old]).kind is MatchKind.EXACT


def test_two_exact_candidates_are_uncertain():
    verdict = MATCHER.match(subject(1200), [subject(1200, id="a"), subject(1200, 1, id="b")])
    assert verdict.kind is MatchKind.UNCERTAIN and set(verdict.candidate_ids) == {"a", "b"}


def test_different_merchants_and_stated_accounts_do_not_match():
    assert MATCHER.match(subject(1200, merchant="BAR SOL"), [subject(1200, id="o", merchant="MERCADONA")]).kind is MatchKind.NEW
    new = subject(1200, account_id="visa", account_stated=True)
    assert MATCHER.match(new, [subject(1200, id="o", account_id="cash", account_stated=True)]).kind is not MatchKind.EXACT


@pytest.mark.parametrize("minutes, resend", [(10, True), (11, False)])
def test_text_resend_window(minutes, resend):
    sent = dt.datetime(2026, 12, 4, 10, 0, tzinfo=dt.timezone.utc)
    docs = {d.id: d for d in (
        SimpleNamespace(id="first", kind=DocumentKind.TEXT, sha256="same", received_at=sent),
        SimpleNamespace(id="again", kind=DocumentKind.TEXT, sha256="same", received_at=sent + dt.timedelta(minutes=minutes)))}
    evidence = [SimpleNamespace(document_id="first", movement_id="lunch")]
    new = NewMovement(type=MovementType.EXPENSE, date=sent.date(), date_status=ValueStatus.CONFIRMED,
                      amount_minor=1200, amount_status=ValueStatus.CONFIRMED,
                      evidence=[NewEvidence(document_id="again", kind=EvidenceKind.MESSAGE, field="*", source_text="lunch 12")])
    matcher = RegistrationMatcher(TextNormalizer(), MatchWindow(), CurrencyCatalog())
    assert (matcher._text_resend(new, docs, evidence, {"lunch"}) == "lunch") is resend
