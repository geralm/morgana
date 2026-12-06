"""FR-EXT-4, rule 4, done-when of Epic 9: in Automatic the agent decides categories, but a value that could not be
read stays empty and pending: no decision fills it."""
from __future__ import annotations

from app.application.operations.commands.movements import NewItem
from app.domain.models.enums import Mode, ValueStatus
from tests.conftest import Harness, StandIns

PENDING = ValueStatus.PENDING


def test_pending_never_filled_in_automatic(harness: Harness) -> None:
    harness.seed_catalog()
    harness.set_mode(Mode.AUTOMATIC)
    StandIns.install_decider(harness.container, StandIns.Decider())
    groceries = harness.category_id("Groceries")
    items = [NewItem(original_text="LECHE", line_total_minor=95, line_total_status=ValueStatus.CONFIRMED,
                     suggested_category_id=groceries),
             NewItem(original_text="HUEVOS", line_total_minor=None, line_total_status=PENDING,
                     suggested_category_id=groceries)]

    result = harness.register(harness.AGENT, None, merchant="MERCADONA", merchant_status=ValueStatus.CONFIRMED,
                              items=items)

    assert result.is_success
    [movement] = harness.rows("movements")
    assert (movement.amount_minor, movement.amount_status) == (None, PENDING)
    eggs = next(i for i in harness.rows("items") if i.original_text == "HUEVOS")
    assert (eggs.line_total_minor, eggs.line_total_status) == (None, PENDING)
    assert (eggs.category_id, eggs.category_source.value, eggs.decided_by.value) == (groceries, "agent_judgment", "agent")
