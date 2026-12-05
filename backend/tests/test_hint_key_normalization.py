"""FR-CLS-5 (brief: tests to propose): a product is hint-matched by its exact text, normalized as data-schema.md
§1 `norm` says: trim, collapse inner whitespace, Unicode NFC, casefold. Accents are kept."""
from app.domain.models.enums import HintKeyType, HintStrength
from app.domain.rules.hint_key import HintKey
from app.shared.text_normalizer import TextNormalizer

NORM = TextNormalizer()


def test_case_spaces_and_unicode_form_give_one_key() -> None:
    decomposed = "PLA\u0301TANO CANARIAS"   # "Á" as A + combining accent
    keys = {HintKey.of_item(t, NORM) for t in ("PLÁTANO CANARIAS", "  plátano   canarias ", "Plátano\tCanarias",
                                                decomposed)}
    assert len(keys) == 1
    key = keys.pop()
    assert key.key_type is HintKeyType.ITEM_TEXT and key.strength is HintStrength.EXACT


def test_accents_are_kept() -> None:
    assert HintKey.of_item("PLÁTANO", NORM) != HintKey.of_item("PLATANO", NORM)


def test_different_texts_stay_different() -> None:
    # Never merged by similarity (FR-CLS-9): one character apart is another product.
    assert HintKey.of_item("LECHE ENTERA 1L", NORM) != HintKey.of_item("LECHE SEMI 1L", NORM)
    assert HintKey.of_item("LECHE ENTERA 1L", NORM) != HintKey.of_item("LECHE ENTERA 1.5L", NORM)


def test_blank_text_has_no_key() -> None:
    assert HintKey.of_item("", NORM) is None
    assert HintKey.of_item("   ", NORM) is None
    assert HintKey.of_merchant(None, NORM) is None


def test_item_and_merchant_keys_never_collide() -> None:
    item, shop = HintKey.of_item("Dia", NORM), HintKey.of_merchant("DIA", NORM)
    assert item.key_norm == shop.key_norm and item != shop
    assert shop.strength is HintStrength.MERCHANT
