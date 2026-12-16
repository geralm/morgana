from __future__ import annotations

import re
from decimal import Decimal

from app.shared.currency_catalog import CurrencyCatalog
from app.shared.result import ErrorDetail, ErrorType, Result


class MoneyParser:
    """A decimal amount as text ("12", "12.5", "12,50") → integer minor units of a currency (rule 7).

    No floats anywhere: the agent passes amounts as strings. More decimals than the currency has,
    thousands separators or signs are refused rather than guessed. A currency sign or code around the number
    ("€4.10", "4,10 €", "4.10 EUR") is accepted (DL-154).
    """

    _PATTERN = re.compile(r"(\d{1,12})(?:[.,](\d{1,4}))?")
    _CURRENCY = re.compile(r"^\s*(?:[€$£¥]|[A-Za-z]{3}\b)?\s*(.*?)\s*(?:[€$£¥]|\b[A-Za-z]{3})?\s*$")

    def __init__(self, currencies: CurrencyCatalog) -> None:
        self._currencies = currencies

    def to_minor(self, text: str, currency: str) -> Result[int, ErrorDetail]:
        exponent = self._currencies.exponent(currency)
        if not exponent.is_success:
            return exponent.propagate()
        bare = self._CURRENCY.fullmatch(text)
        match = self._PATTERN.fullmatch(bare.group(1) if bare else text.strip())
        if match is None:
            return self._invalid(text)
        whole, fraction = match.group(1), match.group(2) or ""
        if len(fraction) > exponent.value:
            return self._invalid(text)
        return Result.ok(int(Decimal(f"{whole}.{fraction or '0'}").scaleb(exponent.value)))

    def to_text(self, minor: int, currency: str) -> Result[str, ErrorDetail]:
        """Minor units → plain decimal text ("1200", "EUR" → "12.00"). Formatting only, no arithmetic on totals."""
        exponent = self._currencies.exponent(currency)
        if not exponent.is_success:
            return exponent.propagate()
        return Result.ok(f"{Decimal(minor).scaleb(-exponent.value):.{exponent.value}f}")

    @staticmethod
    def _invalid(text: str) -> Result[int, ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
            "invalid_amount", "Write the amount as digits with an optional decimal part, e.g. 12.50."))
