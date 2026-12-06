"""VAL-4: line totals minus discounts must equal the receipt total. A mismatch opens one `total_mismatch` card,
the items are still registered, and the card's evidence is only the figures that must add up."""
from __future__ import annotations

from app.application.operations.commands.movements import (
    NewEvidence,
    NewItem,
    NewMovement,
    NewReceiptDiscount,
    RegisterMovementsCommand,
)
from app.domain.models.document import Document
from app.domain.models.enums import DocumentKind, EvidenceKind, MovementType, ReviewKind, ValueStatus
from tests.conftest import TODAY


def _seed_document(harness) -> str:
    document = Document(id="doc-val4", kind=DocumentKind.PHOTO, sha256="0" * 64,
                        received_at=harness.container.clock.now())

    async def add() -> None:
        async with harness.container.unit_of_work_factory.begin() as uow:
            await uow.documents.add(document)
            await uow.commit()
    harness.sync(add())
    return document.id


def _item(text: str, line_total: int | None, discount: int | None = None) -> NewItem:
    status = ValueStatus.PENDING if line_total is None else ValueStatus.CONFIRMED
    return NewItem(original_text=text, line_total_minor=line_total, line_total_status=status, discount_minor=discount)


def _register(harness, total: int, items: list[NewItem], discounts: list[NewReceiptDiscount] | None = None,
              evidence: list[NewEvidence] | None = None):
    movement = NewMovement(type=MovementType.EXPENSE, date=TODAY, date_status=ValueStatus.CONFIRMED, amount_minor=total,
                           amount_status=ValueStatus.CONFIRMED, merchant="MERCADO SOL",
                           merchant_status=ValueStatus.CONFIRMED, items=items,
                           receipt_discounts=discounts or [], evidence=evidence or [])
    done = harness.execute(RegisterMovementsCommand(movements=[movement]), harness.OWNER)
    assert done.is_success
    return done


def _mismatches(harness) -> list:
    return [r for r in harness.rows("review_items") if r.kind is ReviewKind.TOTAL_MISMATCH]


class TestVal4:
    def test_items_adding_up_open_no_card(self, harness):
        _register(harness, 1000, [_item("PAN", 400), _item("LECHE", 700, discount=100)])
        assert _mismatches(harness) == []

    def test_receipt_discounts_count(self, harness):
        _register(harness, 900, [_item("PAN", 400), _item("LECHE", 600)], [NewReceiptDiscount(amount_minor=100)])
        assert _mismatches(harness) == []

    def test_mismatch_opens_one_card_and_keeps_the_items(self, harness):
        done = _register(harness, 1000, [_item("PAN", 400), _item("LECHE", 700)])
        [card] = _mismatches(harness)
        assert card.subject_json["movement_id"] == done.value.created_ids[0]
        assert len([i for i in harness.rows("items") if i.movement_id == done.value.created_ids[0]]) == 2

    def test_not_checked_while_a_line_total_is_pending(self, harness):
        _register(harness, 1000, [_item("PAN", 400), _item("ACEITE", None)])
        assert _mismatches(harness) == []

    def test_card_evidence_is_only_the_figures(self, harness):
        document_id = _seed_document(harness)
        evidence = [NewEvidence(document_id=document_id, kind=EvidenceKind.PHOTO, field=f, item_position=p, source_text=t)
                    for f, p, t in [("merchant", None, "MERCADO SOL"), ("total", None, "TOTAL 10,00"),
                                    ("original_text", 1, "PAN"), ("line_total", 1, "PAN 4,00"),
                                    ("line_total", 2, "LECHE 7,00")]]
        _register(harness, 1000, [_item("PAN", 400), _item("LECHE", 700)], evidence=evidence)
        [item] = _mismatches(harness)
        [card] = harness.sync(harness.container.review_queries.cards([item.id])).value
        assert sorted(e["source_text"] for e in card["evidence"]) == ["LECHE 7,00", "PAN 4,00", "TOTAL 10,00"]
        assert all(e["thumbnail"] for e in card["evidence"])
