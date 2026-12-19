from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

NumberProblem = Literal["unreadable", "several_numbers", "ambiguous", "too_many_decimals"]


@dataclass(frozen=True)
class NumberReading:
    """A number read from a document: `value`, or why it could not be read (shown to the owner, DL-62)."""

    value: Decimal | None
    problem: NumberProblem | None = None
    by_currency: bool = False   # an `ambiguous` mark read as thousands because the currency has fewer decimals


class NumberText:
    """A number as written on a document, rewritten the way Python reads it: '1 234,50 €' → 1234.50.

    The owner's rule (DL-62): a stated value may be normalized, never guessed. '1,234' or '1.234'
    could be a thousand or one point two, so it is refused as `ambiguous` and the owner is asked.
      - Exactly one number in the text: '2 x 2,89' is `several_numbers`, never '22.89'.
      - Both marks: the last one is the decimal mark ('1.234,50', '1,234.50').
      - One mark used several times groups thousands ('1,234,567', '1.234.567').
      - One mark once followed by exactly three digits → `ambiguous`; otherwise it is the decimal mark.
      - Spaces and apostrophes group thousands; signs, letters and currency marks around it are ignored.
      - A digit the reader marked unreadable ('?,?9', '4,1?', '4,1\ufffd') makes the whole number `unreadable`:
        the digits left are never read as a smaller number (FR-EXT-4).
    """

    _CANDIDATE = re.compile(r"(?<![\d.,])[-−–+]?\s?\d(?:[\d.,' ]*\d)?(?:\s?-(?!\d))?")
    _NUMBER = re.compile(r"[-+]?\d+(?:\.\d+)?")
    _UNREAD_DIGIT = re.compile(r"[?\ufffd][\d.,]|[\d.,][?\ufffd]")   # touching the number

    def read(self, text: str | None) -> NumberReading:
        if not text or not text.strip() or self._UNREAD_DIGIT.search(text):
            return NumberReading(None, "unreadable")
        found = self._CANDIDATE.findall(text.replace(" ", " "))
        if not found:
            return NumberReading(None, "unreadable")
        if len(found) > 1:
            return NumberReading(None, "several_numbers")
        token = found[0].strip()
        negative = token[0] in "-−–" or token.endswith("-")
        cleaned = re.sub(r"[^\d,.]", "", token)
        mark = self._decimal_mark(cleaned)
        if mark is None:
            return NumberReading(None, "ambiguous")
        if not self._grouped_by_three(re.sub(r"[^\d,.' ]", "", token).strip(), mark):
            return NumberReading(None, "unreadable")
        if mark == ",":
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
        if cleaned.count(".") > 1 and mark == ".":
            cleaned = cleaned.replace(".", "")              # '1.234.567': dots only group thousands
        if not self._NUMBER.fullmatch(cleaned):
            return NumberReading(None, "unreadable")
        value = Decimal(cleaned)
        return NumberReading(-value if negative else value)

    @staticmethod
    def _grouped_by_three(text: str, mark: str) -> bool:
        """The part before the decimal mark is 1–3 digits, then groups of exactly 3 ('12.3.4' is refused)."""
        whole = text.rsplit(mark, 1)[0] if mark in text else text
        groups = re.split(r"[.,' ]", whole)
        return len(groups) == 1 or (1 <= len(groups[0]) <= 3 and all(len(g) == 3 for g in groups[1:]))

    @staticmethod
    def _decimal_mark(cleaned: str) -> str | None:
        """',' or '.', or None when the text cannot say (one mark followed by three digits)."""
        if "," in cleaned and "." in cleaned:
            return "," if cleaned.rfind(",") > cleaned.rfind(".") else "."
        for mark in (",", "."):
            if cleaned.count(mark) > 1:
                return "," if mark == "." else "."            # repeated mark groups thousands
            if cleaned.count(mark) == 1:
                return None if len(cleaned.split(mark)[1]) == 3 else mark
        return "."


class PrintedAmountReader:
    """An amount as printed → signed integer minor units of a currency, or why not (FR-EXT-4, rule 7).

    More decimals than the currency has → `too_many_decimals`; fewer are padded ('2.5' → 2.50).
    An `ambiguous` amount ('12,240') in a currency with fewer than 3 decimals can only be thousands, so it is read
    that way and marked `by_currency`: the caller keeps it only when the receipt adds up (DL-184).
    """

    _THOUSANDS_MARK = re.compile(r"(?<=\d)[.,](?=\d{3}(?!\d))")

    def __init__(self, numbers: NumberText) -> None:
        self._numbers = numbers

    def read(self, text: str | None, exponent: int) -> NumberReading:
        reading = self._numbers.read(text)
        if reading.problem == "ambiguous" and text is not None and exponent < 3:
            thousands = self._numbers.read(self._THOUSANDS_MARK.sub("", text))
            if thousands.value is not None:
                return NumberReading(thousands.value.scaleb(exponent).to_integral_value(), by_currency=True)
        if reading.value is None:
            return reading
        if -reading.value.as_tuple().exponent > exponent:  # type: ignore[operator]
            return NumberReading(None, "too_many_decimals")
        return NumberReading(reading.value.scaleb(exponent).to_integral_value())

    @staticmethod
    def minor(reading: NumberReading) -> int | None:
        return None if reading.value is None else int(reading.value)
