"""FR-MOD-3, AC-8 scenario 2, DL-111: a plan step whose record changed after the plan was made does not run; it
becomes a `plan_step_invalidated` card holding the step's exact command. Steps on unchanged records run as written."""
from __future__ import annotations

from app.application.operations.commands.movements import EditFieldsCommand
from app.domain.models.enums import Mode, ReviewKind, ReviewStatus
from tests.conftest import Harness


def test_revalidation_marks_changed_target_invalid(harness: Harness) -> None:
    lunch = harness.register(harness.OWNER, 1200, note="lunch").value.created_ids[0]
    dinner = harness.register(harness.OWNER, 3000, note="dinner").value.created_ids[0]
    harness.set_mode(Mode.PLANNING)
    plan_id = harness.submit_plan([
        {"tool": "edit_fields", "args": {"movement_id": lunch, "note": "team lunch"}, "description": "Rename the lunch"},
        {"tool": "edit_fields", "args": {"movement_id": dinner, "note": "dinner with Ana"}, "description": "Rename the dinner"}])
    assert harness.execute(EditFieldsCommand(record_type="movement", record_id=lunch,
                                             changes={"note": "lunch at work"}), harness.OWNER).is_success

    steps = harness.run_plan(plan_id, Mode.AUTOMATIC)

    assert steps["s1"]["status"] == "invalidated"
    assert steps["s2"]["status"] == "done"
    assert harness.get("movements", lunch).note == "lunch at work"     # the owner's change stands
    assert harness.get("movements", dinner).note == "dinner with Ana"
    [card] = [r for r in harness.rows("review_items") if r.kind is ReviewKind.PLAN_STEP_INVALIDATED]
    assert card.status is ReviewStatus.OPEN and card.id == steps["s1"]["review_item_ids"][0]
    assert card.proposed_operation_json == harness.get("plans", plan_id).steps_json[0]["command"]
    assert card.subject_json["changed_ids"] == [lunch]
