from __future__ import annotations

from dataclasses import dataclass, field

from app.application.review.cards.card_wording import CardWording
from app.domain.models.account import Account
from app.domain.models.category import Category
from app.domain.models.classification import EquivalenceGroup, Hint
from app.domain.models.document import Document, Evidence
from app.domain.models.movement import Item, Movement
from app.domain.models.review import ReviewItem


@dataclass
class CardContext:
    """What the builder may look at, read once per request (no I/O in the builder)."""

    text: CardWording
    accounts: dict[str, Account] = field(default_factory=dict)
    categories: dict[str, Category] = field(default_factory=dict)
    items: dict[str, Item] = field(default_factory=dict)                  # products named by classify cards
    hints: dict[str, Hint] = field(default_factory=dict)
    equivalences: dict[str, EquivalenceGroup] = field(default_factory=dict)   # groups a removal names
    movements: dict[str, Movement] = field(default_factory=dict)
    evidence: dict[str, list[Evidence]] = field(default_factory=dict)      # by movement id
    documents: dict[str, Document] = field(default_factory=dict)          # by message id
    review_items: dict[str, ReviewItem] = field(default_factory=dict)     # targets of resolve_review
