from __future__ import annotations

import unicodedata


class TextNormalizer:
    """`norm(text)` from data-schema.md §1: trim, collapse inner whitespace to one
    space, Unicode NFC, casefold.

    Used for hint keys and merchant comparison only; originals are stored untouched.
    """

    def normalize(self, text: str) -> str:
        collapsed = " ".join(text.split())
        return unicodedata.normalize("NFC", collapsed).casefold()
