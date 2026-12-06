"""AC-8 scenarios 1 and 3, rule 3: in Planning a receipt and a submitted plan write no financial record, and an
agent write is refused by the operations layer whatever the tools offered."""
from __future__ import annotations

from app.application.ingestion.incoming_file import IncomingFile
from app.application.operations.commands.movements import NewMovement, RegisterMovementsCommand
from app.domain.models.enums import Mode, MovementType, ValueStatus
from tests.conftest import TODAY, Harness, StandIns

FINANCIAL = ("movements", "items", "links", "accounts", "categories", "review_items")


def test_planning_writes_nothing(harness: Harness) -> None:
    lunch = harness.register(harness.OWNER, 1200, note="lunch").value.created_ids[0]
    harness.set_mode(Mode.PLANNING)
    StandIns.install_ingestion(harness.container, reader=StandIns.Reader(set()))
    before = {t: harness.snapshot()[t] for t in FINANCIAL}

    read = harness.sync(harness.container.ingestion.run(
        IncomingFile("doc-1", "receipts.pdf", "application/pdf", b"%PDF-1.4 receipts"), "doc-1"))
    harness.submit_plan([
        {"tool": "register_movements", "args": {"movements": [{"type": "expense", "amount": "3", "note": "coffee"}]},
         "description": "Coffee 3.00"},
        {"tool": "edit_fields", "args": {"movement_id": lunch, "note": "team lunch"}, "description": "Rename the lunch"}])
    refused = harness.execute(RegisterMovementsCommand(movements=[NewMovement(
        type=MovementType.EXPENSE, date=TODAY, date_status=ValueStatus.CONFIRMED, amount_minor=300,
        amount_status=ValueStatus.CONFIRMED)]), harness.AGENT)

    assert read.planned_commands                       # the would-be registrations, for the plan (DL-115)
    assert not refused.is_success and refused.error_details.code == "mode_forbidden"
    assert {t: harness.snapshot()[t] for t in FINANCIAL} == before
    assert len(harness.rows("plans")) == 1
