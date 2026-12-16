"""A reimbursement split over the products' categories (DL-84, FR-MOV-4): category rows add up to the total."""
from __future__ import annotations

from datetime import timedelta

from conftest import TODAY

from app.application.operations.commands.classification import Classification, ClassifyCommand
from app.application.operations.commands.movements import NewItem
from app.domain.models.enums import MovementType, ValueStatus
from app.domain.rules.spending_rule import SpendingRule


def test_allocation_floors_and_gives_leftover_cents_to_the_largest_lines():
    assert SpendingRule.allocate(100, [100, 200, 400]) == [14, 28, 58]
    assert SpendingRule.allocate(2, [100, 100, 100]) == [1, 1, 0]          # ties: the earlier line
    assert sum(SpendingRule.allocate(1001, [3, 7, 11, 13])) == 1001


def test_category_rows_add_up_to_the_net_total(harness):
    harness.seed_catalog()
    lines = [NewItem(original_text=t, line_total_minor=a, line_total_status=ValueStatus.CONFIRMED)
             for t, a in (("LECHE", 100), ("DETERGENTE", 200), ("ACEITE", 400))]
    shop = harness.register(harness.OWNER, 700, items=lines).value.created_ids[0]
    groceries, cleaning = harness.category_id("Groceries"), harness.category_id("Cleaning")
    milk, soap, oil = harness.items_of(shop)
    assert harness.execute(ClassifyCommand(classifications=[
        Classification(record_type="item", record_id=milk.id, category_id=groceries),
        Classification(record_type="item", record_id=soap.id, category_id=cleaning),
        Classification(record_type="item", record_id=oil.id, category_id=groceries)]), harness.OWNER).is_success
    harness.register(harness.OWNER, 100, TODAY + timedelta(days=1), type=MovementType.REIMBURSEMENT, links_to=[shop])

    found = harness.sync(harness.container.query_engine.spending(TODAY, TODAY + timedelta(days=1),
                                                                  group_by="category")).value
    by_group = {r["group"].rsplit(" › ", 1)[-1]: r["amount_minor"] for r in found.rows}
    assert by_group == {"Groceries": 100 - 14 + 400 - 58, "Cleaning": 200 - 28}
    assert sum(by_group.values()) == found.totals["amount_minor"] == 600
