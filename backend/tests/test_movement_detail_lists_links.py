"""FR-MOV-3, FR-DSH-1: a movement's detail lists its active links from both sides, each with its role and a brief
of the movement on the other end. A reimbursement linked to its expense shows the link on each of them."""
from __future__ import annotations

from datetime import date

from app.application.operations.commands.movements import LinkCommand
from app.application.query.movement_browser import MovementBrowser
from app.domain.models.enums import LinkKind, MovementType


def test_movement_detail_lists_links(harness) -> None:
    expense = harness.register(harness.OWNER, 4000).value.created_ids[0]
    refund = harness.register(harness.OWNER, 1000, date(2026, 12, 4), MovementType.REIMBURSEMENT).value.created_ids[0]
    linked = harness.execute(LinkCommand(kind=LinkKind.REIMBURSEMENT_OF, from_movement_id=refund,
                                         to_movement_id=expense), harness.OWNER)
    assert linked.is_success
    browser = MovementBrowser(harness.container.unit_of_work_factory)

    expense_links = harness.sync(browser.detail(expense)).value["links"]
    refund_links = harness.sync(browser.detail(refund)).value["links"]

    assert [(link["kind"], link["role"], link["other"]["id"], link["other"]["amount_minor"])
            for link in expense_links] == [(LinkKind.REIMBURSEMENT_OF.value, "to", refund, 1000)]
    assert [(link["kind"], link["role"], link["other"]["id"], link["other"]["amount_minor"])
            for link in refund_links] == [(LinkKind.REIMBURSEMENT_OF.value, "from", expense, 4000)]
    assert expense_links[0]["id"] == refund_links[0]["id"]
