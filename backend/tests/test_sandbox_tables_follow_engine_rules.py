"""FR-ANA-2, DL-131, INV-2, INV-3: the input tables of a custom calculation follow the query engine's rules. Their
sums and left-out counts equal the engine's own figures; income only when asked; unread values are empty."""
from __future__ import annotations

from app.application.operations.commands.movements import NewItem, NewMovement, RegisterMovementsCommand
from app.application.query.analysis_filters import AnalysisFilters
from app.domain.models.enums import MovementType, ValueStatus
from tests.conftest import TODAY, Harness

C, P = ValueStatus.CONFIRMED, ValueStatus.PENDING


def _seed(harness: Harness) -> None:
    movements = [
        NewMovement(type=MovementType.EXPENSE, date=TODAY, date_status=C, amount_minor=1485, amount_status=C,
                    merchant="MERCADONA", merchant_status=C, items=[
                        NewItem(original_text="LECHE ENTERA 1L", line_total_minor=89, line_total_status=C),
                        NewItem(original_text="DETERGENTE", line_total_minor=450, line_total_status=C, discount_minor=50),
                        NewItem(original_text="LECHE SEMI", line_total_minor=None, line_total_status=P)]),
        NewMovement(type=MovementType.EXPENSE, date=TODAY, date_status=C, amount_minor=None, amount_status=P,
                    merchant="LIDL", merchant_status=C),
        NewMovement(type=MovementType.EXPENSE, date=TODAY, date_status=C, amount_minor=2000, amount_status=C,
                    merchant="BAR ?", merchant_status=P),
        NewMovement(type=MovementType.INCOME, date=TODAY, date_status=C, amount_minor=150000, amount_status=C),
    ]
    assert harness.execute(RegisterMovementsCommand(movements=movements), harness.OWNER).is_success


def test_sandbox_tables_follow_engine_rules(harness: Harness) -> None:
    _seed(harness)
    engine = harness.container.query_engine

    table = harness.sync(engine.table_for_sandbox("movements")).value
    spending = harness.sync(engine.spending(None, None)).value
    assert sum(r["amount_minor"] for r in table.rows) == spending.totals["amount_minor"] == 3485
    assert table.excluded_pending["count"] == spending.excluded_pending["count"] == 1
    assert {r["type"] for r in table.rows} == {"expense"}                       # INV-3: expenses by default
    assert next(r for r in table.rows if r["amount_minor"] == 2000)["merchant"] is None   # unread: empty, not guessed

    income = harness.sync(engine.table_for_sandbox("movements", filters=AnalysisFilters(types=(MovementType.INCOME,))))
    assert [(r["type"], r["amount_minor"]) for r in income.value.rows] == [("income", 150000)]

    milk = AnalysisFilters(item_text="leche")
    items = harness.sync(engine.table_for_sandbox("items", filters=milk)).value
    by_engine = harness.sync(engine.spending(None, None, milk)).value
    assert sum(r["line_total_minor"] - r["discount_minor"] for r in items.rows) == by_engine.totals["amount_minor"] == 89
    assert items.excluded_pending["count"] == by_engine.excluded_pending["count"] == 1

    chosen = harness.sync(engine.table_for_sandbox("items", columns=("text", "line_total_minor"))).value
    assert chosen.rows == [{"text": "DETERGENTE", "line_total_minor": 450}, {"text": "LECHE ENTERA 1L", "line_total_minor": 89}]
    refused = harness.sync(engine.table_for_sandbox("movements", columns=("note",)))
    assert not refused.is_success and refused.error_details.details["columns"] == ["note"]
