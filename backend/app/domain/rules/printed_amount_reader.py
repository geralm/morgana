from __future__ import annotations

import re
from decimal import Decimal


class PrintedAmountReader:
    """An amount exactly as printed on a receipt → signed integer minor units, or None (FR-EXT-4, rule 7).

    The extraction model copies values as printed and never computes (agents.md §2); this turns the
    text into a number deterministically. Anything it cannot read with certainty is None (`pending`):
      - one number only: `"2 x 2,89"` is refused, not multiplied;
      - decimal comma or point (`4,19`, `4.19`); thousands groups of three (`1.234,56`, `1,234.56`,
        `1 234,56`, `1'234.56`);
      - a single separator followed by exactly three digits is a thousands separator, unless the
        currency itself has three decimals (then it is ambiguous → None);
      - more decimals than the currency has → None; fewer are padded (`2.5` → 2.50);
      - currency signs, codes and VAT letters around the number are ignored (`4,19 € B`, `EUR 12.00`);
      - a leading or trailing minus (`-1,00`, `1,00-`) makes it negative.
    """

    _NUMBER = re.compile(r"(?<![\d.,])[-−–]?\s?\d(?:[\d.,' ]*\d)?(?:\s?-(?!\d))?")

    def read(self, text: str | None, exponent: int) -> int | None:
        if not text:
            return None
        numbers = [m.group(0) for m in self._NUMBER.finditer(text.replace(" ", " "))]
        if len(numbers) != 1:
            return None
        token = numbers[0].strip()
        negative = token[0] in "-−–" or token.endswith("-")
        digits = token.strip("-−– ")
        value = self._decimal(digits, exponent)
        if value is None:
            return None
        minor = int(value.scaleb(exponent))
        return -minor if negative else minor

    def _decimal(self, text: str, exponent: int) -> Decimal | None:
        if not any(c in text for c in ".,' "):
            return Decimal(text)
        last = max(text.rfind("."), text.rfind(","))
        if last == -1:
            return self._grouped(text)                      # only spaces or apostrophes: thousands
        mark, whole, fraction = text[last], text[:last], text[last + 1:]
        if mark in whole:
            return self._grouped(text)                      # "1.234.567": every mark is a thousands mark
        if len(fraction) == 3 and not any(c in whole for c in ".,' "):
            # "1.234" / "1,234": thousands, unless the currency has three decimals (ambiguous).
            return None if exponent == 3 else self._grouped(text)
        if not fraction.isdigit() or len(fraction) > exponent:
            return None
        whole_value = self._grouped(whole) if any(c in whole for c in ".,' ") else Decimal(whole)
        return None if whole_value is None else whole_value + Decimal(f"0.{fraction}")

    @staticmethod
    def _grouped(text: str) -> Decimal | None:
        """Digits with one kind of thousands separator, groups of exactly three after the first."""
        groups = re.split(r"[.,' ]", text)
        if len({c for c in text if c in ".,' "}) != 1:
            return None
        if not (1 <= len(groups[0]) <= 3) or any(len(g) != 3 for g in groups[1:]):
            return None
        if not all(g.isdigit() for g in groups):
            return None
        return Decimal("".join(groups))
