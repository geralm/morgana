from __future__ import annotations

import datetime as dt
from typing import ClassVar

from app.application.review.cards.card_key import CardKey
from app.application.review.cards.card_message import CardDate, CardJoin, CardMessage, CardMoney, CardValue


class CardWording:
    """Builds what a card says as messages (DL-171): keys and values, never text. The frontend words them in the
    owner's language (DL-48) and formats money and dates. `currency` is the home currency amounts are in."""

    KEYS: ClassVar[frozenset[str]] = frozenset(k.value for k in CardKey)

    def __init__(self, currency: str | None) -> None:
        self._currency = currency or ""

    def t(self, key: str, **values: CardValue) -> CardValue:
        """The message for `key`; a key the wording does not have is shown as the key itself."""
        return CardMessage(CardKey(key), values) if key in self.KEYS else key

    def has(self, key: str) -> bool:
        return key in self.KEYS

    def field(self, name: str) -> CardValue:
        """A field's name ("the amount"); a field the wording does not name is shown by its own name."""
        return self.t(f"field.{name}") if self.has(f"field.{name}") else name

    def money(self, minor: int | None) -> CardValue:
        return CardMoney(minor, self._currency)

    @staticmethod
    def date(value: dt.date | str | None) -> CardValue:
        if value is None:
            return "—"
        return CardDate(value.isoformat() if isinstance(value, dt.date) else str(value))

    @staticmethod
    def join(parts: list[CardValue], separator: str) -> CardJoin:
        return CardJoin(tuple(parts), separator)

    def quote(self, text: CardValue) -> CardValue:
        return self.t("quote", text=text)
