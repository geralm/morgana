"""DL-184, FR-EXT-4: a movement is "to confirm" only while a value its totals need is unread (type, date, amount,
merchant, a line total). The 22 Nov PALI receipt kept weighed lines with an unread quantity and unit price after the
owner gave every line total, so it never left "to confirm". Its completion counts come from the server."""
from __future__ import annotations

from decimal import Decimal

from app.application.operations.commands.movements import EditFieldsCommand, NewItem
from app.application.query.movement_browser import MovementBrowser, MovementFilter, MovementStatus
from app.domain.models.enums import ValueStatus

PENDING, CONFIRMED = ValueStatus.PENDING, ValueStatus.CONFIRMED


def _weighed_receipt(harness) -> str:
    items = [NewItem(original_text="CHORIZO CRIO", quantity_status=PENDING, unit_price_status=PENDING,
                     line_total_status=PENDING),
             NewItem(original_text="TORTA POLLO", quantity_status=PENDING, unit_price_minor=20000,
                     unit_price_status=CONFIRMED, line_total_minor=80000, line_total_status=CONFIRMED)]
    done = harness.register(harness.OWNER, amount=None, merchant="PALI", merchant_status=CONFIRMED, items=items)
    return done.value.created_ids[0]


def _row(harness, movement_id: str, status: MovementStatus | None = None) -> dict | None:
    page = harness.sync(MovementBrowser(harness.container.unit_of_work_factory).page(MovementFilter(status=status)))
    return next((m for m in page.value["movements"] if m["id"] == movement_id), None)


def test_completion_counts(harness) -> None:
    movement_id = _weighed_receipt(harness)
    row = _row(harness, movement_id)
    assert (row["pending"], row["resolved"], row["needed"]) == (True, 4, 6)   # amount and one line total unread


def test_pending_clears_after_item_edits(harness) -> None:
    movement_id = _weighed_receipt(harness)
    chorizo = harness.items_of(movement_id)[0]
    for command in (EditFieldsCommand(record_type="item", record_id=chorizo.id, changes={"line_total_minor": 216700}),
                    EditFieldsCommand(record_type="movement", record_id=movement_id, changes={"amount_minor": 296700})):
        assert harness.execute(command, harness.OWNER).is_success

    row = _row(harness, movement_id, MovementStatus.CONFIRMED)
    assert row is not None and (row["pending"], row["resolved"], row["needed"]) == (False, 6, 6)
    assert _row(harness, movement_id, MovementStatus.TO_CONFIRM) is None
    still = harness.items_of(movement_id)
    assert (still[0].quantity_status, still[1].quantity_status) == (PENDING, PENDING)   # shown on their lines
    assert still[1].quantity is None and still[1].unit_price_minor == Decimal(20000)
