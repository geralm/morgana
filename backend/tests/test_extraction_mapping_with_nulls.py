"""FR-EXT-4, DL-62: a value the model returned as null, or printed in a way that cannot be read for certain,
is stored empty with status `pending`; nothing is filled in. Checked from the extraction result to the store."""
from __future__ import annotations

import dataclasses

from app.application.ingestion.extraction_checker import CheckContext, ExtractionChecker
from app.application.ingestion.extraction_result import ExtractedItem, ExtractionResult, Read
from app.application.operations.commands.movements import RegisterMovementsCommand
from app.domain.models.enums import EvidenceKind, ValueStatus
from app.domain.rules.card_number_masker import CardNumberMasker
from app.domain.rules.currency_detector import CurrencyDetector
from app.domain.rules.number_text import NumberText
from app.domain.rules.printed_date_reader import PrintedDateReader

CHECKER = ExtractionChecker(CardNumberMasker(), NumberText(), PrintedDateReader(), CurrencyDetector({"EUR", "USD"}))
CTX = CheckContext("doc-1", EvidenceKind.DOCUMENT_TEXT, "EUR", 2, [])


def _item(text: str, line_total: str | None) -> ExtractedItem:
    return ExtractedItem(original_text=Read(value=text), line_total=Read(value=line_total, source_text=f"{text} {line_total or '?'}"))


def _receipt(**values: Read) -> ExtractionResult:
    fields = {"merchant": Read(value="MERCADO SOL"), "date": Read(value="05/12/2026"), "total": Read(value="4,19"),
              "items": [_item("NARANJAS", "4,19")]}
    fields.update(values)
    return ExtractionResult(document_type="receipt", **fields)


class TestNullsBecomePending:
    def test_null_total_merchant_and_date_are_pending(self):
        checked = CHECKER.check(_receipt(total=Read(), merchant=Read(), date=Read()), CTX)
        m = checked.movement
        assert (m.amount_minor, m.amount_status) == (None, ValueStatus.PENDING)
        assert (m.merchant, m.merchant_status) == (None, ValueStatus.PENDING)
        assert (m.date, m.date_status) == (None, ValueStatus.PENDING)
        assert {p.field for p in checked.pending} == {"total", "merchant", "date"}

    def test_null_line_total_is_pending_and_other_items_are_read(self):
        checked = CHECKER.check(_receipt(total=Read(value="5,30"),
                                         items=[_item("NARANJAS", "4,19"), _item("ACEITE", None), _item("PAN", "1,11")]), CTX)
        items = checked.movement.items
        assert [i.line_total_minor for i in items] == [419, None, 111]
        assert items[1].line_total_status is ValueStatus.PENDING
        assert [(p.field, p.item_position) for p in checked.pending] == [("line_total", 2)]

    def test_values_that_cannot_be_read_for_certain_are_not_guessed(self):
        checked = CHECKER.check(_receipt(total=Read(value="1,234"),
                                         items=[_item("NARANJAS", "?,?9"), _item("2 X LECHE", "2 x 0,95")]), CTX)
        assert checked.movement.amount_minor is None
        assert [i.line_total_minor for i in checked.movement.items] == [None, None]
        problems = {(p.field, p.item_position): p.problem for p in checked.pending}
        assert problems[("total", None)] == "ambiguous"
        assert problems[("line_total", 2)] == "several_numbers"

    def test_optional_values_not_printed_are_not_pending(self):
        checked = CHECKER.check(_receipt(), CTX)
        assert checked.pending == []
        assert checked.movement.items[0].unit_price_minor is None


class TestPendingIsStoredEmpty:
    def test_registered_movement_keeps_pending_values_empty(self, harness):
        checked = CHECKER.check(_receipt(total=Read(), items=[_item("ACEITE", None)]), CTX)
        movement = dataclasses.replace(checked.movement, evidence=[])   # no document row in this store
        done = harness.execute(RegisterMovementsCommand(movements=[movement]), harness.OWNER)
        assert done.is_success
        stored = harness.get("movements", done.value.created_ids[0])
        assert (stored.amount_minor, stored.amount_status) == (None, ValueStatus.PENDING)
        [item] = [i for i in harness.rows("items") if i.movement_id == stored.id]
        assert (item.line_total_minor, item.line_total_status) == (None, ValueStatus.PENDING)
