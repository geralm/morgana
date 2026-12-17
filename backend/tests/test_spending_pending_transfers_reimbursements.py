"""What spending leaves out and what it subtracts (FR-ANA-4, FR-ANA-5, FR-MOV-4, FR-MOV-5, INV-2, INV-3)."""
from __future__ import annotations

from datetime import timedelta

from conftest import TODAY

from app.application.operations.commands.catalog import CreateAccountCommand
from app.application.operations.commands.classification import Classification, ClassifyCommand
from app.application.operations.commands.movements import NewItem, NewMovement, RegisterMovementsCommand
from app.application.query.analysis_filters import AnalysisFilters
from app.domain.models.enums import AccountKind, MovementType, ValueStatus

C, P = ValueStatus.CONFIRMED, ValueStatus.PENDING


def test_pending_values_are_left_out_and_counted_and_links_are_subtracted(harness):
    harness.seed_catalog()
    engine = harness.container.query_engine
    savings = harness.execute(CreateAccountCommand(account_name="Savings", kind=AccountKind.BANK),
                              harness.OWNER).value.created_ids[0]
    lines = [NewItem(original_text="LECHE", line_total_minor=300, line_total_status=C),
             NewItem(original_text="HUEVOS", line_total_status=P),
             NewItem(original_text="QUESO", line_total_status=P)]
    shop = harness.register(harness.OWNER, 900, merchant="Mercadona", merchant_status=C, items=lines).value.created_ids[0]
    groceries = harness.category_id("Groceries")
    assert harness.execute(ClassifyCommand(classifications=[
        Classification(record_type="item", record_id=i.id, category_id=groceries) for i in harness.items_of(shop)]),
        harness.OWNER).is_success
    shoes = harness.register(harness.OWNER, 5000, note="shoes").value.created_ids[0]
    harness.register(harness.OWNER, 1500, TODAY + timedelta(days=1), type=MovementType.REFUND, links_to=[shoes])
    harness.register(harness.OWNER, 700, type=MovementType.REIMBURSEMENT)              # linked to nothing
    harness.register(harness.OWNER, 30000, type=MovementType.TRANSFER, counter_account_id=savings)
    harness.register(harness.OWNER, 2500, type=MovementType.INCOME)
    undated = NewMovement(type=MovementType.EXPENSE, date=None, date_status=P, amount_minor=1200, amount_status=C)
    assert harness.execute(RegisterMovementsCommand(movements=[undated]), harness.OWNER).is_success

    net = harness.sync(engine.spending(TODAY, TODAY + timedelta(days=1))).value
    # 900 + 5000 − 1500 (linked refund); the transfer, the income and the unlinked reimbursement are not spending
    assert (net.basis, net.totals["amount_minor"], net.totals["linked_back_minor"]) == ("net", 4400, 1500)
    assert net.excluded_pending["count"] == 1                                          # the undated expense
    gross = harness.sync(engine.spending(TODAY, TODAY + timedelta(days=1), net=False)).value
    assert (gross.basis, gross.totals["amount_minor"]) == ("gross", 5900)

    food = harness.sync(engine.spending(TODAY, TODAY, AnalysisFilters(
        category_ids=(harness.category_id("Food"),)))).value                          # a parent includes Groceries
    assert food.totals["amount_minor"] == 300
    assert food.excluded_pending["count"] == 2                                         # the two unread lines (AC-9)
