from __future__ import annotations

import re


class CardNumberMasker:
    """Reduces card and account numbers to their last 4 digits (INV-10).

    Applied to every text before it is stored or logged: document text, evidence
    source text, chat messages and account identifiers (data-schema.md §4).
    Recognized (agents.md §2 `mask`):
      - IBANs (`ES91 2100 0418 4502 0005 1332`),
      - 13–19 digit sequences, optionally grouped by spaces or dashes, except an
        unbroken 13-digit run, which is treated as an EAN-13 product barcode (DL-31),
      - partly masked numbers (`**** 1234`, `XXXX-XXXX-XXXX-1234`, `4111 11** **** 1234`).
    Each match becomes `****` + its last 4 digits. Masking is idempotent.
    """

    MASK_PREFIX = "****"

    _IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30}\b")
    _DIGIT_RUN = re.compile(r"(?<![\d*X•])\d(?:[ -]?\d){12,18}(?![\d*X•])")
    _PARTLY_MASKED = re.compile(r"(?<![\w*•])(?:[\d*X•]{1,4}[ -]?){1,5}[*X•][\d*X•]*[ -]?\d{4}(?!\d)")

    def mask(self, text: str) -> str:
        masked = self._IBAN.sub(self._replace, text)
        masked = self._DIGIT_RUN.sub(self._replace, masked)
        return self._PARTLY_MASKED.sub(self._replace, masked)

    def last4(self, text: str) -> str | None:
        """Last 4 digits of the first card or account number in `text`, if any."""
        for pattern in (self._IBAN, self._DIGIT_RUN, self._PARTLY_MASKED):
            for match in pattern.finditer(text):
                if not self._is_barcode(match.group(0)):
                    return re.sub(r"\D", "", match.group(0))[-4:]
        return None

    def _replace(self, match: re.Match[str]) -> str:
        if self._is_barcode(match.group(0)):
            return match.group(0)
        return self.MASK_PREFIX + re.sub(r"\D", "", match.group(0))[-4:]

    def _is_barcode(self, text: str) -> bool:
        """An unbroken 13-digit run is an EAN-13 barcode, not a card number (DL-31)."""
        return len(text) == 13 and text.isdigit()
