"""Done-when of Epic 10 (FR-MOD-2): run in Pilot, each plan step becomes an approval card and nothing is written;
run in Automatic, the steps are committed as the agent's and the outcome message carries the completion report."""
from __future__ import annotations

from app.domain.models.enums import Actor, DecidedBy, Mode, ReviewKind, ReviewStatus
from tests.conftest import Harness

STEPS = [{"tool": "register_movements", "args": {"movements": [{"type": "expense", "amount": "4", "note": "bread"}]},
          "description": "Bread 4.00"}]


def test_plan_pilot_proposes_each_step(harness: Harness) -> None:
    dinner = harness.register(harness.OWNER, 3000, note="dinner").value.created_ids[0]
    harness.set_mode(Mode.PLANNING)
    plan_id = harness.submit_plan([*STEPS, {"tool": "edit_fields", "args": {"movement_id": dinner, "amount": "31"},
                                            "description": "The dinner was 31"}])

    steps = harness.run_plan(plan_id, Mode.PILOT)

    assert [(s["status"], s["result"]) for s in steps.values()] == [("done", "proposed"), ("done", "proposed")]
    cards = [r for r in harness.rows("review_items") if r.status is ReviewStatus.OPEN
             and r.kind is ReviewKind.PROPOSED_CHANGE]
    assert {c.id for c in cards} == {i for s in steps.values() for i in s["review_item_ids"]}
    assert [m.note for m in harness.rows("movements")] == ["dinner"]
    assert harness.get("movements", dinner).amount_minor == 3000


def test_plan_automatic_commits_with_report(harness: Harness) -> None:
    harness.set_mode(Mode.PLANNING)
    plan_id = harness.submit_plan(STEPS)

    steps = harness.run_plan(plan_id, Mode.AUTOMATIC)

    assert steps["s1"]["status"] == "done" and steps["s1"]["result"] == "committed"
    [bread] = harness.rows("movements")
    assert (bread.amount_minor, bread.decided_by) == (400, DecidedBy.AGENT)
    group = harness.get("operation_groups", steps["s1"]["group_id"])
    assert (group.actor, group.mode) == (Actor.PLAN_EXECUTOR, Mode.AUTOMATIC)
    [told] = [m for m in harness.rows("messages") if m.role.value == "assistant"]
    [report] = [a for a in told.attachments_json if a["type"] == "report"]
    assert [(r["amount_minor"], r["note"]) for r in report["registered"]] == [(400, "bread")]
