"""FR-MOD-6, DL-106: switching from Automatic to Pilot changes nothing already decided: no card reopens, and the
agent's decisions are still listed (tool and API) for Review and Undo."""
from __future__ import annotations

import asyncio
import datetime as dt
import json

from app.agents.tools.turn_context import TurnContext
from app.application.conversation.message_service import TurnFacts
from app.application.operations.commands.movements import NewEvidence
from app.domain.models.enums import EvidenceKind, Mode, ValueStatus
from tests.conftest import TODAY, Harness, StandIns


def test_switch_to_pilot_keeps_decisions(harness: Harness) -> None:
    yesterday = TODAY - dt.timedelta(days=1)
    harness.register(harness.OWNER, 1200, yesterday, note="lunch")
    harness.set_mode(Mode.AUTOMATIC)
    StandIns.install_decider(harness.container, StandIns.Decider())
    harness.register(harness.AGENT, 1250, yesterday, merchant="BAR PEPE", merchant_status=ValueStatus.CONFIRMED,
        evidence=[NewEvidence(document_id=harness.seed_document(), kind=EvidenceKind.PHOTO, field="total",
                              source_text="12,50")])
    records = {t: harness.snapshot()[t] for t in ("movements", "items", "links", "review_items")}

    harness.set_mode(Mode.PILOT)

    assert {t: harness.snapshot()[t] for t in ("movements", "items", "links", "review_items")} == records
    [listed] = harness.sync(harness.container.review_queries.agent_decisions()).value
    assert [c["chosen"] for c in listed["cards"]] == [{"key": "option.same", "values": {}}]   # "Same purchase"
    turn = TurnContext("m-ask", None, "what did you decide?", TurnFacts(Mode.PILOT, "EUR", TODAY, None))
    tools = {t.name: t for t in harness.container.tool_binder.tools_for(Mode.PILOT, turn)}
    found = json.loads(asyncio.run(tools["list_agent_decisions"].ainvoke({})))
    assert [d["group_id"] for d in found["decisions"]] == [listed["group_id"]]
