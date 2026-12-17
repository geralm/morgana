"""Net vs gross spending (FR-MOV-4, INV-2, INV-3, DL-70, DL-72): the figures the owner sees come from here."""
from __future__ import annotations

from datetime import timedelta

from conftest import TODAY

from app.application.operations.commands.catalog import CreateAccountCommand
from app.application.query.analysis_filters import AnalysisFilters
from app.application.query.query_engine import QueryEngine
from app.domain.models.enums import AccountKind, MovementType


def test_net_gross_and_what_is_never_spending(harness):
    savings = harness.execute(CreateAccountCommand(account_name="Savings", kind=AccountKind.BANK), harness.OWNER).value.created_ids[0]
    dinner = harness.register(harness.OWNER, 4000, note="dinner").value.created_ids[0]
    harness.register(harness.OWNER, 2000, TODAY + timedelta(days=1), type=MovementType.REIMBURSEMENT, links_to=[dinner])
    harness.register(harness.OWNER, 150000, type=MovementType.INCOME, note="salary")
    harness.register(harness.OWNER, 30000, type=MovementType.TRANSFER, counter_account_id=savings)
    harness.register(harness.OWNER, None, note="dinner, amount unread")
    engine = QueryEngine(harness.container.unit_of_work_factory, harness.container.text_normalizer)

    net = harness.sync(engine.spending(TODAY, None)).value
    gross = harness.sync(engine.spending(TODAY, None, net=False)).value
    assert (net.basis, net.totals["amount_minor"], net.totals["movements"]) == ("net", 2000, 1)
    assert (gross.basis, gross.totals["amount_minor"]) == ("gross", 4000)
    assert net.excluded_pending["count"] == 1

    by_words = harness.sync(engine.spending(None, None, AnalysisFilters(text="DINNER"))).value
    assert by_words.totals["amount_minor"] == 2000
