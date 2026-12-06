"""Rule 3 / NFR-1 / AC-8 (third scenario): the tools bound per mode when the assistant graph is built."""
from __future__ import annotations

import datetime as dt

import pytest

from app.agents.tools.turn_context import TurnContext
from app.application.conversation.message_service import TurnFacts
from app.domain.models.enums import Mode

READ = {"list_movements", "get_record", "list_review_items", "find_candidates", "list_catalog", "list_agent_decisions"}
ANALYSE = {"query_spending", "compare_periods", "rank", "price_history", "compare_prices", "make_chart", "export_excel", "run_python"}
WRITE = {"register_movements", "edit_fields", "edit_item", "classify", "soft_delete", "delete_matching", "restore", "undo_group", "link",
         "unlink"}
PROPOSE = {"propose_account", "propose_category", "propose_hint", "propose_equivalence_group",
           "propose_removing_equivalence_group", "propose_resolution"}   # agents.md §3: resolve via language is Pilot/Automatic only
PLAN = {"submit_plan"}


def _turn(mode: Mode) -> TurnContext:
    facts = TurnFacts(mode=mode, home_currency="EUR", today=dt.date(2026, 12, 4), default_account_id="a1",
                      accounts={"Main": "a1"})
    return TurnContext("m1", "d1", "Lunch 12 euros", facts)


def _bound(harness, mode: Mode) -> set[str]:  # type: ignore[no-untyped-def]
    return {tool.name for tool in harness.container.tool_binder.tools_for(mode, _turn(mode))}


def test_planning_has_no_write_or_propose_tool(harness) -> None:  # type: ignore[no-untyped-def]
    assert _bound(harness, Mode.PLANNING) == READ | ANALYSE | PLAN


@pytest.mark.parametrize("mode", [Mode.PILOT, Mode.AUTOMATIC])
def test_pilot_and_automatic_get_read_write_and_propose_tools(harness, mode: Mode) -> None:  # type: ignore[no-untyped-def]
    assert _bound(harness, mode) == READ | ANALYSE | WRITE | PROPOSE
