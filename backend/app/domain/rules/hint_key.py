from __future__ import annotations

from dataclasses import dataclass

from app.domain.models.enums import HintKeyType, HintStrength
from app.shared.text_normalizer import TextNormalizer


@dataclass(frozen=True)
class HintKey:
    """The `(key_type, key_norm)` of a hint (operations.md §5, data-schema.md §1 `norm`).

    A product is hint-matched only by its exact original text, normalized (FR-CLS-5); a merchant key
    only ever suggests. Blank text has no key.
    """

    key_type: HintKeyType
    key_norm: str

    @property
    def strength(self) -> HintStrength:
        return HintStrength.EXACT if self.key_type is HintKeyType.ITEM_TEXT else HintStrength.MERCHANT

    @classmethod
    def of_item(cls, original_text: str | None, normalizer: TextNormalizer) -> "HintKey | None":
        return cls._of(HintKeyType.ITEM_TEXT, original_text, normalizer)

    @classmethod
    def of_merchant(cls, merchant: str | None, normalizer: TextNormalizer) -> "HintKey | None":
        return cls._of(HintKeyType.MERCHANT, merchant, normalizer)

    @classmethod
    def _of(cls, key_type: HintKeyType, text: str | None, normalizer: TextNormalizer) -> "HintKey | None":
        norm = normalizer.normalize(text or "")
        return cls(key_type, norm) if norm else None
