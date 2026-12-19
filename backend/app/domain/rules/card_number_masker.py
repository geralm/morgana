from __future__ import annotations

import re


class CardNumberMasker:
    """Reduces card and account numbers to their last 4 digits (INV-10).

    Applied to every text before it is stored or logged: document text, evidence
    source text, chat messages and account identifiers (data-schema.md §4).
    Recognized (agents.md §2 `mask`):
      - IBANs (`ES91 2100 0418 4502 0005 1332`),
      - 13–19 digits, unbroken or in groups of 1–6 joined by single spaces or dashes (how cards are printed:
        4-4-4-4, 4-6-5), except an unbroken 13-digit run, which is an EAN-13 product barcode (DL-31). A longer
        group never joins the next one, so a barcode and the price printed after it stay apart (DL-184),
      - partly masked numbers (`**** 1234`, `XXXX-XXXX-XXXX-1234`, `4111 11** **** 1234`).
    Each match becomes `****` + its last 4 digits. Masking is idempotent.
    """

    MASK_PREFIX = "****"

    _IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30}\b")
    _DIGIT_RUN = re.compile(r"(?<![\d*X•])(?:\d{13,19}|\d{1,6}(?:[ -]\d{1,6}){1,5})(?![\d*X•])")
    _PARTLY_MASKED = re.compile(r"(?<![\w*•])(?:[\d*X•]{1,4}[ -]?){1,5}[*X•][\d*X•]*[ -]?\d{4}(?!\d)")

    def mask(self, text: str) -> str:
        masked = self._IBAN.sub(self._replace, text)
        masked = self._DIGIT_RUN.sub(self._replace, masked)
        return self._PARTLY_MASKED.sub(self._replace, masked)

    def last4(self, text: str) -> str | None:
        """Last 4 digits of the first card or account number in `text`, if any."""
        for pattern in (self._IBAN, self._DIGIT_RUN, self._PARTLY_MASKED):
            for match in pattern.finditer(text):
                if not self._is_barcode(match.group(0)) and self._card_length(match.group(0)):
                    return re.sub(r"\D", "", match.group(0))[-4:]
        return None

    def _replace(self, match: re.Match[str]) -> str:
        if self._is_barcode(match.group(0)) or not self._card_length(match.group(0)):
            return match.group(0)
        return self.MASK_PREFIX + re.sub(r"\D", "", match.group(0))[-4:]

    def _is_barcode(self, text: str) -> bool:
        """An unbroken 13-digit run is an EAN-13 barcode, not a card number (DL-31)."""
        return len(text) == 13 and text.isdigit()

    @staticmethod
    def _card_length(text: str) -> bool:
        """IBANs and partly masked numbers always qualify; a run of digits only with 13–19 of them."""
        return not text.replace(" ", "").replace("-", "").isdigit() or 13 <= len(re.sub(r"\D", "", text)) <= 19
