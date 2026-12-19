from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class CurrencyReading:
    code: str | None        # ISO 4217 when certain; None when the sign is ambiguous (e.g. "$" abroad)
    printed: str | None     # the sign or code as printed
    foreign: bool           # differs from the home currency (FR-EXT-7)


@dataclass(frozen=True)
class PrintedAmount:
    """An amount as read (`value`) and the whole printed line it comes from (`line`)."""

    value: str | None
    line: str | None
    total: bool = False   # the receipt total's line


class CurrencyDetector:
    """Which currency a receipt is in, from the signs and codes printed on it (FR-EXT-7).

    Nothing printed → the home currency (no evidence of a foreign one). OCR's `ε` for `€` is the euro.
    A shared sign (`$`, `kr`, `¥`) is the home currency when the home currency uses it; otherwise it is
    foreign with no certain code. Codes and signs that disagree → foreign with no certain code.

    Where a currency counts (DL-81): anywhere in the printed currency field; on amount lines, only next to a
    number. A symbol (`€`, `$`, `£`) on either side; a code or a sign made of letters (`EUR`, `kr`, `lei`) after
    the number on any line ("2,49 EUR"), before it only on the total line ("TOTAL EUR 20,00"). So product
    names that happen to be currency codes ("GEL DUCHA", "CHAMPU GEL 2,49") never make a receipt foreign.
    """

    _SIGNS = {
        "€": "EUR", "ε": "EUR", "£": "GBP", "₹": "INR", "₩": "KRW", "₺": "TRY", "₽": "RUB", "₪": "ILS",
        "฿": "THB", "₫": "VND", "₱": "PHP", "₴": "UAH", "₦": "NGN", "R$": "BRL", "US$": "USD", "U$S": "USD",
        "C$": "CAD", "CA$": "CAD", "A$": "AUD", "AU$": "AUD", "NZ$": "NZD", "MX$": "MXN", "HK$": "HKD",
        "S$": "SGD", "zł": "PLN", "Kč": "CZK", "Ft": "HUF", "lei": "RON", "CHF": "CHF", "Fr.": "CHF",
        "₡": "CRC",
    }
    _SHARED = {
        "$": {"USD", "MXN", "CAD", "AUD", "NZD", "ARS", "CLP", "COP", "UYU", "HKD", "SGD", "TWD", "DOP", "CUP"},
        "kr": {"SEK", "NOK", "DKK", "ISK"},
        "¥": {"JPY", "CNY"},
        "¢": {"CRC"},   # Costa Rican receipts print the colón as the cent sign
    }
    _CODE = re.compile(r"(?<![A-Za-z])([A-Z]{3})(?![A-Za-z])")
    _NUMBER = r"\d(?:[\d.,' ]*\d)?"

    def __init__(self, known_codes: frozenset[str]) -> None:
        self._known = known_codes
        tokens = sorted([*self._SIGNS, *self._SHARED], key=len, reverse=True)
        symbols = [t for t in tokens if not re.search(r"[A-Za-z]", t)]
        words = [t for t in tokens if re.search(r"[A-Za-z]", t)]
        sym = "|".join(map(re.escape, symbols))
        word = "|".join(map(re.escape, words)) + r"|[A-Z]{3}"
        self._after = re.compile(rf"{self._NUMBER}\s?((?:{sym})|(?:{word}))(?![A-Za-z])")
        self._symbol_before = re.compile(rf"((?:{sym}))\s?{self._NUMBER}")
        self._word_before = re.compile(rf"(?<![A-Za-z])((?:{word}))\.?\s?{self._NUMBER}")

    def detect(self, printed: str | None, amounts: list[PrintedAmount], home: str) -> CurrencyReading:
        home = home.upper()
        texts = [printed] if printed else []
        for amount in amounts:
            for text in (amount.value, amount.line):
                if text:
                    texts += self._next_to_numbers(text, amount.total)
        return self._read(texts, home)

    def _next_to_numbers(self, text: str, total: bool) -> list[str]:
        """The currency signs and codes printed next to a number in `text` (DL-81)."""
        found = [m.group(1) for m in self._after.finditer(text)]
        found += [m.group(1) for m in self._symbol_before.finditer(text)]
        if total:
            found += [m.group(1) for m in self._word_before.finditer(text)]
        return found

    def _read(self, texts: list[str], home: str) -> CurrencyReading:
        candidates: set[str] = set()
        ambiguous_sign: str | None = None
        shown: str | None = None
        for text in texts:
            for sign, code in sorted(self._SIGNS.items(), key=lambda kv: -len(kv[0])):
                if sign in text:
                    candidates.add(code)
                    shown = shown or sign
                    text = text.replace(sign, " ")
            for match in self._CODE.finditer(text):
                if match.group(1) in self._known:
                    candidates.add(match.group(1))
                    shown = shown or match.group(1)
            for sign, codes in self._SHARED.items():
                if re.search(rf"(?<![A-Za-z]){re.escape(sign)}(?![A-Za-z])", text):
                    if home in codes:
                        candidates.add(home)
                    else:
                        ambiguous_sign = sign
                    shown = shown or sign
        if ambiguous_sign and not candidates:
            return CurrencyReading(None, ambiguous_sign, True)
        if not candidates:
            return CurrencyReading(home, None, False)
        if len(candidates) > 1:
            return CurrencyReading(None, shown, True)
        code = candidates.pop()
        return CurrencyReading(code, shown, code != home)
