"""FR-MOD-4: the mode the owner chooses on a plan card is saved, as the owner's own settings change, and stays
after the plan has run."""
from __future__ import annotations

from app.domain.models.enums import Actor, Mode
from tests.conftest import Harness


def test_plan_choice_mode_persists(harness: Harness) -> None:
    harness.set_mode(Mode.PLANNING)
    plan_id = harness.submit_plan([{"tool": "register_movements", "description": "Coffee 3.00",
                                    "args": {"movements": [{"type": "expense", "amount": "3", "note": "coffee"}]}}])

    harness.run_plan(plan_id, Mode.PILOT)

    assert harness.sync(_settings(harness)).mode is Mode.PILOT
    switch = [a for a in harness.rows("audit") if a.record_type == "settings" and a.trigger_id == plan_id]
    assert [(a.actor, a.after_json["mode"]) for a in switch] == [(Actor.USER_CHAT, "pilot")]


async def _settings(harness: Harness):  # type: ignore[no-untyped-def]
    async with harness.container.unit_of_work_factory.read() as uow:
        return (await uow.settings.get()).value
