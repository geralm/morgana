"""DL-184 on the owner's PALI receipt (14 Oct, CRC): amounts printed '12,240' are read as thousands because
the colón has 2 decimals, and kept only when the receipt adds up (VAL-4); a promotion line is its product's
discount, with the line total as printed (FR-EXT-2). Otherwise they stay pending as DL-62 asks (FR-EXT-4)."""
from __future__ import annotations

from app.application.ingestion.extraction_checker import CheckContext, ExtractionChecker
from app.application.ingestion.extraction_result import ExtractedItem, ExtractionResult, Read
from app.domain.models.enums import EvidenceKind, ValueStatus
from app.domain.rules.card_number_masker import CardNumberMasker
from app.domain.rules.currency_detector import CurrencyDetector
from app.domain.rules.number_text import NumberText
from app.domain.rules.printed_date_reader import PrintedDateReader


def _item(name: str, line_total: str, quantity: str | None = None, unit_price: str | None = None,
          discount: str | None = None) -> ExtractedItem:
    return ExtractedItem(original_text=Read(value=name), line_total=Read(value=line_total, source_text=line_total),
                         quantity=Read(value=quantity), unit_price=Read(value=unit_price),
                         discount=Read(value=discount, source_text=discount and f"PROMO AC06 {discount}"))


def _pali(total: str = "12,240") -> ExtractionResult:
    return ExtractionResult(
        document_type="receipt", merchant=Read(value="PALI GENERAL VIEJO"), date=Read(value="14/10/26"),
        currency_printed=Read(value="¢"), total=Read(value=total, source_text=f"Total ¢ {total}"),
        items=[_item("SNACKPACK KI", "2,000"), _item("GALL MARIA", "1,960", "2", "980"),
               _item("Q CRE DP", "2,220"), _item("LECHE COND N", "1,320"),
               _item("SOLVIDRIO", "5,700", "6", "950", discount="-1,750"), _item("LIMON MESINA", "790")])


def _check(result: ExtractionResult):
    checker = ExtractionChecker(CardNumberMasker(), NumberText(), PrintedDateReader(), CurrencyDetector({"CRC", "USD"}))
    return checker.check(result, CheckContext("doc-1", EvidenceKind.PHOTO, "CRC", 2, []))


class TestReceiptReconcilesByCurrency:
    def test_promo_line_is_item_discount(self):
        checked = _check(_pali())
        movement = checked.movement
        assert movement.amount_minor == 1224000 and movement.amount_status is ValueStatus.CONFIRMED
        sol = movement.items[4]
        assert (sol.line_total_minor, sol.discount_minor, sol.unit_price_minor) == (570000, 175000, 95000)
        assert [i.line_total_status for i in movement.items] == [ValueStatus.CONFIRMED] * 6
        assert checked.pending == []

    def test_amount_reads_thousands_by_currency_only_when_it_adds_up(self):
        checked = _check(_pali(total="12,999"))
        movement = checked.movement
        assert movement.amount_minor is None and movement.amount_status is ValueStatus.PENDING
        assert movement.items[0].line_total_minor is None
        assert movement.items[5].line_total_minor == 79000            # '790' was never ambiguous
        assert {(p.field, p.problem) for p in checked.pending} >= {("total", "ambiguous"), ("line_total", "ambiguous")}
