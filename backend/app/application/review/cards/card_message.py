from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Union

from app.application.review.cards.card_key import CardKey


@dataclass(frozen=True)
class CardMessage:
    """A text a card shows, as a key of the frontend's card wording and the values that fill it (DL-171).
    A plain `str` value is data shown as it is: a merchant, a product as printed, a category's name."""

    key: CardKey
    values: dict[str, CardValue] = field(default_factory=dict)

    def json(self) -> dict[str, Any]:
        return {"key": self.key.value, "values": {name: CardValues.json(v) for name, v in self.values.items()}}


@dataclass(frozen=True)
class CardMoney:
    """An amount in minor units of `currency`, formatted by the frontend; `None` reads as "amount missing"."""

    minor: int | None
    currency: str

    def json(self) -> dict[str, Any]:
        return {"money": self.minor, "currency": self.currency}


@dataclass(frozen=True)
class CardDate:
    """A day, ISO `YYYY-MM-DD`, formatted by the frontend in the owner's language."""

    date: str

    def json(self) -> dict[str, Any]:
        return {"date": self.date}


@dataclass(frozen=True)
class CardJoin:
    """Values shown one after the other, with `separator` between them (a list, lines, a sentence's parts)."""

    parts: tuple[CardValue, ...]
    separator: str

    def json(self) -> dict[str, Any]:
        return {"join": [CardValues.json(p) for p in self.parts], "separator": self.separator}


CardValue = Union[str, int, CardMessage, CardMoney, CardDate, CardJoin]


class CardValues:
    """A card value as JSON: plain text and numbers as they are, the rest as their objects."""

    @staticmethod
    def json(value: CardValue) -> Any:
        return value if isinstance(value, (str, int)) else value.json()

    @staticmethod
    def for_agent(encoded: Any) -> str:
        """A card value, already JSON, as the agent reads it: plain text as it is, the rest as compact JSON of its key
        and values (the agent reads codes, never the wording)."""
        return encoded if isinstance(encoded, str) else json.dumps(encoded, ensure_ascii=False, separators=(",", ":"))
