from __future__ import annotations

from typing import Any

from app.domain.rules.card_number_masker import CardNumberMasker


class StoredCommandMasker:
    """INV-10 for a stored command (a proposal or a plan step): every free-text value is masked. Ids are left alone
    (a UUID with dashes could look like a card number to the masker)."""

    _ID_LISTS = ("links_to", "separate_from")   # movement ids without an `_ids` suffix (FR-MOV-2, DL-65)

    def __init__(self, masker: CardNumberMasker) -> None:
        self._masker = masker

    def mask(self, value: Any, key: str = "") -> Any:
        if isinstance(value, dict):
            return {k: self.mask(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [self.mask(v, key) for v in value]
        if isinstance(value, str) and not (key == "id" or key.endswith(("_id", "_ids")) or key in self._ID_LISTS
                                           or key == "command"):
            return self._masker.mask(value)
        return value
