"""OPS-2: a plan step that needs a step which did not run is skipped and listed with the step it needed; steps that
need nothing still run."""
from __future__ import annotations

from app.application.operations.commands.movements import EditFieldsCommand
from app.domain.models.enums import Mode
from tests.conftest import Harness


def test_dependent_steps_skipped(harness: Harness) -> None:
    lunch = harness.register(harness.OWNER, 1200, note="lunch").value.created_ids[0]
    dinner = harness.register(harness.OWNER, 3000, note="dinner").value.created_ids[0]
    harness.set_mode(Mode.PLANNING)
    plan_id = harness.submit_plan([
        {"tool": "edit_fields", "args": {"movement_id": lunch, "note": "team lunch"}, "description": "Rename the lunch"},
        {"tool": "edit_fields", "args": {"movement_id": dinner, "note": "dinner with Ana"}, "description": "Rename the dinner",
         "depends_on": ["s1"]},
        {"tool": "register_movements", "args": {"movements": [{"type": "expense", "amount": "3", "note": "coffee"}]},
         "description": "Coffee 3.00"}])
    harness.execute(EditFieldsCommand(record_type="movement", record_id=lunch, changes={"note": "lunch at work"}),
                    harness.OWNER)

    steps = harness.run_plan(plan_id, Mode.AUTOMATIC)

    assert [steps[s]["status"] for s in ("s1", "s2", "s3")] == ["invalidated", "skipped", "done"]
    assert steps["s2"]["because"] == ["s1"]
    assert harness.get("movements", dinner).note == "dinner"
    assert [m.note for m in harness.rows("movements") if m.note == "coffee"] == ["coffee"]
