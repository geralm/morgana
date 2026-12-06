"""FR-MOD-5, DL-104, rule 2: the completion report is read from the audit log of the message, not from the model;
there is none when the agent made no change on its own in Automatic."""
from __future__ import annotations

from app.application.operations.commands.movements import NewItem
from app.application.operations.context import Context
from app.application.reports.completion_report import CompletionReport
from app.domain.models.enums import Actor, Mode, TriggerType, ValueStatus
from tests.conftest import Harness, StandIns

C = ValueStatus.CONFIRMED


def _receipt(harness: Harness, ctx: Context) -> None:
    groceries, cleaning = harness.category_id("Groceries"), harness.category_id("Cleaning")
    harness.register(ctx, 550, merchant="MERCADONA", merchant_status=C, items=[
        NewItem(original_text="LECHE", line_total_minor=100, line_total_status=C, suggested_category_id=groceries),
        NewItem(original_text="LEJIA", line_total_minor=None, line_total_status=ValueStatus.PENDING,
                suggested_category_id=cleaning),
        NewItem(original_text="PILAS", line_total_minor=450, line_total_status=C)])


def test_completion_report_from_records(harness: Harness) -> None:
    harness.seed_catalog()
    harness.set_mode(Mode.AUTOMATIC)
    StandIns.install_decider(harness.container, StandIns.Decider())
    report = CompletionReport(harness.container.unit_of_work_factory, harness.container.review_queries)

    _receipt(harness, harness.AGENT)
    found = harness.sync(report.build(harness.AGENT.trigger_id)).value

    [movement] = harness.rows("movements")
    agent_items = [i for i in harness.rows("items") if i.category_source and i.category_source.value == "agent_judgment"]
    assert [r["id"] for r in found["registered"]] == [movement.id]
    assert found["classified"] == {"by_hint": 0, "by_agent": len(agent_items)} == {"by_hint": 0, "by_agent": 2}
    assert found["pending_values"] == 1
    open_cards = [c for c in harness.rows("review_items") if c.status.value == "open"]
    assert found["cards_open"] == len(open_cards) == 1   # PILAS: no suggestion, so the owner picks its category
    [decision] = found["decisions"]
    assert decision["kind"] == "classification" and len(decision["cards"]) == 2

    assert harness.sync(report.build(harness.OWNER.trigger_id)).value is None
    harness.set_mode(Mode.PILOT)
    _receipt(harness, Context(Actor.AGENT, TriggerType.MESSAGE, "pilot-message"))
    assert harness.sync(report.build("pilot-message")).value is None
