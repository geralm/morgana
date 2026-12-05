"""AC-6, FR-EDT-6, DL-105: "delete everything from March" is one delete_matching call: one group whose summary has
the count, total, unread amounts, user-reviewed records and links removed; one undo restores every record and link."""
from __future__ import annotations

import asyncio
import datetime as dt
import json

from app.agents.tools.turn_context import TurnContext
from app.application.conversation.message_service import TurnFacts
from app.application.operations.commands.undo import UndoGroupCommand
from app.domain.models.enums import Lifecycle, Mode, MovementType
from tests.conftest import TODAY, Harness

BOOKKEEPING = frozenset({"version", "updated_at"})


def test_bulk_delete_report_and_undo(harness: Harness) -> None:
    dinner = harness.register(harness.OWNER, 4000, dt.date(2026, 3, 3), note="dinner").value.created_ids[0]
    harness.register(harness.OWNER, 2500, dt.date(2026, 3, 10), note="books")
    harness.register(harness.OWNER, None, dt.date(2026, 3, 20), note="taxi")
    harness.register(harness.OWNER, 2000, dt.date(2026, 3, 5), type=MovementType.REIMBURSEMENT, links_to=[dinner])
    harness.register(harness.OWNER, 900, dt.date(2026, 4, 1), note="april")
    harness.set_mode(Mode.AUTOMATIC)
    before = {t: harness.snapshot(BOOKKEEPING)[t] for t in ("movements", "links")}

    turn = TurnContext("m-delete", None, "delete everything from March", TurnFacts(Mode.AUTOMATIC, "EUR", TODAY, None))
    tools = {t.name: t for t in harness.container.tool_binder.tools_for(Mode.AUTOMATIC, turn)}
    result = json.loads(asyncio.run(tools["delete_matching"].ainvoke({"date_from": "2026-03-01", "date_to": "2026-03-31"})))

    assert result["status"] == "committed"
    assert result["summary"] == {"records_affected": 4, "total_amount_minor": 8500, "pending_amounts": 1,
                                 "user_reviewed": 4, "links_removed": 1}
    left = [m.note for m in harness.rows("movements") if m.lifecycle is Lifecycle.ACTIVE]
    assert left == ["april"]

    assert harness.execute(UndoGroupCommand(group_id=result["group_id"]), harness.OWNER).is_success
    assert {t: harness.snapshot(BOOKKEEPING)[t] for t in ("movements", "links")} == before
