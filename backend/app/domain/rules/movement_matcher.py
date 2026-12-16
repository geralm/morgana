from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import Enum

from app.domain.models.enums import MovementType
from app.domain.rules.footprint_matcher import FootprintMatcher
from app.shared.text_normalizer import TextNormalizer


@dataclass(frozen=True)
class MatchWindow:
    """Matching thresholds (operations.md §4, DL-64). Constants of the rule, like VAL-3's (DL-6)."""

    exact_days: int = 1
    uncertain_days: int = 3
    uncertain_percent: int = 10          # of the larger amount
    uncertain_floor_major: int = 2       # 2.00 in the home currency, whichever is larger
    text_resend_minutes: int = 10

    def uncertain_tolerance(self, a: int, b: int, exponent: int) -> int:
        """Largest amount difference (minor units) that is still an uncertain match."""
        return max(max(a, b) * self.uncertain_percent // 100, self.uncertain_floor_major * 10 ** exponent)


class MatchKind(Enum):
    NEW = "new"
    DUPLICATE = "duplicate"      # rule 2: same receipt content
    EXACT = "exact"              # rule 3: one candidate, attach the evidence
    UNCERTAIN = "uncertain"      # rule 4: candidates for the owner


@dataclass(frozen=True)
class MatchSubject:
    """What matching looks at in a movement, new or existing."""

    type: MovementType
    amount_minor: int | None
    date: dt.date | None
    merchant: str | None = None
    account_id: str | None = None
    account_stated: bool = False         # stated by the owner or printed; a defaulted account never conflicts
    from_document: bool = False          # has photo or document-text evidence (DL-68)
    id: str | None = None                # existing movements only
    separate_from: frozenset[str] = field(default_factory=frozenset)
    products: tuple[str, ...] = ()       # normalized names of its product lines (DL-160)


@dataclass(frozen=True)
class MatchVerdict:
    kind: MatchKind
    candidate_ids: tuple[str, ...] = ()
    rule: str | None = None              # "FR-DUP-2", "FR-DUP-3", "FR-DUP-4"


class MovementMatcher:
    """Rules 2–5 of operations.md §4 for one new movement against active existing ones (FR-DUP-1).

    1–6 order: a pair the owner called separate is never compared (rule 5, DL-65); same receipt content →
    duplicate (rule 2, both from documents); exactly one exact candidate → exact (rule 3); several exact
    or any plausible one → uncertain (rule 4). A plausible one is asked about only when it can be the same
    purchase (DL-160): a typed entry against a document, or two documents from the same merchant whose
    footprints are alike; two typed entries never are. A movement without amount or date is not compared: nothing
    certain can be said about it. Rules 1 and 6 (same file, resends) work on documents, not movements.
    """

    def __init__(self, normalizer: TextNormalizer, window: MatchWindow, exponent: int,
                 footprints: FootprintMatcher | None = None) -> None:
        self._norm = normalizer
        self._footprints = footprints or FootprintMatcher()
        self._window = window
        self._exponent = exponent

    def match(self, new: MatchSubject, existing: list[MatchSubject]) -> MatchVerdict:
        if new.amount_minor is None or new.date is None:
            return MatchVerdict(MatchKind.NEW)
        exact: list[str] = []
        uncertain: list[str] = []
        for old in existing:
            if old.id is None or old.amount_minor is None or old.date is None or self._separate(new, old):
                continue
            if self._same_receipt(new, old):
                return MatchVerdict(MatchKind.DUPLICATE, (old.id,), "FR-DUP-2")
            if old.type is not new.type or self._merchants_conflict(new.merchant, old.merchant):
                continue
            days = abs((new.date - old.date).days)
            if (old.amount_minor == new.amount_minor and days <= self._window.exact_days
                    and not self._accounts_conflict(new, old)):
                exact.append(old.id)
            elif (days <= self._window.uncertain_days and abs(old.amount_minor - new.amount_minor)
                  <= self._window.uncertain_tolerance(old.amount_minor, new.amount_minor, self._exponent)
                  and self._can_be_same_purchase(new, old)):
                uncertain.append(old.id)
        if len(exact) == 1:
            return MatchVerdict(MatchKind.EXACT, tuple(exact), "FR-DUP-3")
        if exact or uncertain:
            return MatchVerdict(MatchKind.UNCERTAIN, tuple(exact + uncertain), "FR-DUP-4")
        return MatchVerdict(MatchKind.NEW)

    @staticmethod
    def _separate(new: MatchSubject, old: MatchSubject) -> bool:
        return (old.id in new.separate_from) or (new.id is not None and new.id in old.separate_from)

    def _same_receipt(self, new: MatchSubject, old: MatchSubject) -> bool:
        return (new.from_document and old.from_document and new.merchant is not None and old.merchant is not None
                and self._norm.normalize(new.merchant) == self._norm.normalize(old.merchant)
                and new.date == old.date and new.amount_minor == old.amount_minor)

    def _can_be_same_purchase(self, new: MatchSubject, old: MatchSubject) -> bool:
        """DL-160: who may be asked "same purchase?"."""
        if new.from_document != old.from_document:
            return True                                   # a typed entry against a document
        if not new.from_document:
            return False                                  # two typed entries
        return (bool(new.merchant) and bool(old.merchant) and not self._merchants_conflict(new.merchant, old.merchant)
                and self._footprints.alike(new.products, old.products))

    def _merchants_conflict(self, a: str | None, b: str | None) -> bool:
        if not a or not b:
            return False
        x, y = self._norm.normalize(a), self._norm.normalize(b)
        return not (x == y or x in y or y in x)

    @staticmethod
    def _accounts_conflict(new: MatchSubject, old: MatchSubject) -> bool:
        return (new.account_stated and old.account_stated and new.account_id is not None
                and old.account_id is not None and new.account_id != old.account_id)
