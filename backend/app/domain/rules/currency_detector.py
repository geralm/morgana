from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class CurrencyReading:
    code: str | None        # ISO 4217 when certain; None when the sign is ambiguous (e.g. "$" abroad)
    printed: str | None     # the sign or code as printed
    foreign: bool           # differs from the home currency (FR-EXT-7)


class CurrencyDetector:
    """Which currency a receipt is in, from the signs and codes printed on it (FR-EXT-7).

    Nothing printed → the home currency (no evidence of a foreign one). OCR's `ε` for `€` is the euro.
    A shared sign (`$`, `kr`, `¥`) is the home currency when the home currency uses it; otherwise it is
    foreign with no certain code. Codes and signs that disagree → foreign with no certain code.
    """

    _SIGNS = {
        "€": "EUR", "ε": "EUR", "£": "GBP", "₹": "INR", "₩": "KRW", "₺": "TRY", "₽": "RUB", "₪": "ILS",
        "฿": "THB", "₫": "VND", "₱": "PHP", "₴": "UAH", "₦": "NGN", "R$": "BRL", "US$": "USD", "U$S": "USD",
        "C$": "CAD", "CA$": "CAD", "A$": "AUD", "AU$": "AUD", "NZ$": "NZD", "MX$": "MXN", "HK$": "HKD",
        "S$": "SGD", "zł": "PLN", "Kč": "CZK", "Ft": "HUF", "lei": "RON", "CHF": "CHF", "Fr.": "CHF",
    }
    _SHARED = {
        "$": {"USD", "MXN", "CAD", "AUD", "NZD", "ARS", "CLP", "COP", "UYU", "HKD", "SGD", "TWD", "DOP", "CUP"},
        "kr": {"SEK", "NOK", "DKK", "ISK"},
        "¥": {"JPY", "CNY"},
    }
    _CODE = re.compile(r"(?<![A-Za-z])([A-Z]{3})(?![A-Za-z])")

    def __init__(self, known_codes: frozenset[str]) -> None:
        self._known = known_codes

    def detect(self, printed: str | None, texts: list[str], home: str) -> CurrencyReading:
        home = home.upper()
        candidates: set[str] = set()
        ambiguous_sign: str | None = None
        shown: str | None = None
        for text in ([printed] if printed else []) + [t for t in texts if t]:
            for sign, code in sorted(self._SIGNS.items(), key=lambda kv: -len(kv[0])):
                if sign in text:
                    candidates.add(code); shown = shown or sign
                    text = text.replace(sign, " ")
            for match in self._CODE.finditer(text):
                if match.group(1) in self._known:
                    candidates.add(match.group(1)); shown = shown or match.group(1)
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
