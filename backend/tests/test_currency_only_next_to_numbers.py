"""FR-EXT-7, DL-81: on amount lines a currency counts only next to a number; product names that are currency
codes ("GEL DUCHA") never make a receipt foreign."""
import pytest

from app.domain.rules.currency_detector import CurrencyDetector, PrintedAmount
from app.shared.currency_catalog import CurrencyCatalog

DETECTOR = CurrencyDetector(CurrencyCatalog().codes())


@pytest.mark.parametrize("printed, amounts", [
    ("€", [PrintedAmount("1,00", "GEL DUCHA 1,00"), PrintedAmount("20,00", "TOTAL 20,00 €", total=True)]),
    (None, [PrintedAmount("2,49", "CHAMPU GEL 2,49"), PrintedAmount("2,49", "TOTAL 2,49", total=True)]),
    (None, [PrintedAmount("1,20", "TAZA CUP 1,20")]),
    (None, [PrintedAmount("3,00", "PAN GBP 3,00")]),          # a code before an amount counts only on the total
    (None, [PrintedAmount("2,00", "KRUPS kr")]),               # "kr" with no number next to it
    ("ε", [PrintedAmount("4,19 ε B", "ORANGES A JUS 4,19 ε B")]),   # OCR's ε is the euro
])
def test_home_currency_receipts_stay_home(printed, amounts) -> None:  # type: ignore[no-untyped-def]
    reading = DETECTOR.detect(printed, amounts, "EUR")
    assert (reading.code, reading.foreign) == ("EUR", False)


@pytest.mark.parametrize("printed, amounts, code", [
    (None, [PrintedAmount("12.50", "Burger 12.50 USD")], "USD"),
    (None, [PrintedAmount("40.00", "TOTAL USD 40.00", total=True)], "USD"),
    (None, [PrintedAmount("£5.00", "Tea £5.00")], "GBP"),
    ("$", [PrintedAmount("10.00", "TOTAL $10.00", total=True)], None),   # "$" abroad: foreign, code unknown
    (None, [PrintedAmount("45,00", "Kaffe 45,00 kr")], None),
    ("EUR", [PrintedAmount("5.00", "Item 5.00 USD")], None),             # signs disagree
])
def test_foreign_currency_next_to_a_number_is_detected(printed, amounts, code) -> None:  # type: ignore[no-untyped-def]
    reading = DETECTOR.detect(printed, amounts, "EUR")
    assert reading.foreign and reading.code == code


def test_a_shared_sign_is_home_when_home_uses_it() -> None:
    reading = DETECTOR.detect(None, [PrintedAmount("45,00", "Kaffe 45,00 kr")], "SEK")
    assert (reading.code, reading.foreign) == ("SEK", False)
