"""FR-EXT-5, DL-94, rule 4: a fragment whose type is unclear ("twenty… yesterday") registers nothing in Pilot or
Automatic: an `unclear_type` card asks Expense or Income. Choosing registers it with that type, audited and undoable.
A pending type never reaches the records, whoever sends it."""
from __future__ import annotations

import asyncio
import datetime as dt
import json

import pytest

from app.agents.tools.turn_context import TurnContext
from app.application.conversation.message_service import TurnFacts
from app.application.operations.commands.movements import NewMovement, RegisterMovementsCommand
from app.application.operations.commands.review import ResolveReviewCommand
from app.application.operations.commands.undo import UndoGroupCommand
from app.application.operations.context import Context
from app.domain.models.enums import Actor, Lifecycle, Mode, MovementType, TriggerType, ValueStatus
from tests.conftest import TODAY, Harness

OWNER = Context(Actor.USER_CHAT, TriggerType.REVIEW, "tap")
YESTERDAY = TODAY - dt.timedelta(days=1)


def _say_unclear(harness: Harness, mode: Mode) -> dict:  # type: ignore[type-arg]
    turn = TurnContext("m1", None, "twenty… yesterday", TurnFacts(mode, "EUR", TODAY, None))
    tools = {t.name: t for t in harness.container.tool_binder.tools_for(mode, turn)}
    return json.loads(asyncio.run(tools["register_movements"].ainvoke(
        {"movements": [{"type": "unclear", "amount": "20", "date": YESTERDAY.isoformat()}]})))


@pytest.mark.parametrize("mode", [Mode.PILOT, Mode.AUTOMATIC])
@pytest.mark.parametrize("choice, kind", [("as_expense", MovementType.EXPENSE), ("as_income", MovementType.INCOME)])
def test_unclear_type_never_registers(harness: Harness, mode: Mode, choice: str, kind: MovementType) -> None:
    harness.set_mode(mode)
    _say_unclear(harness, mode)

    assert harness.rows("movements") == []
    [card] = harness.sync(harness.container.review_queries.list()).value
    assert card["kind"] == "unclear_type"
    assert [o["id"] for o in card["options"]] == ["as_expense", "as_income"] and card["allows_text_reply"]

    chosen = harness.execute(ResolveReviewCommand(review_item_id=card["id"], option_id=choice,
                                                  card_version=card["version"]), OWNER)
    assert chosen.is_success
    [movement] = harness.rows("movements")
    assert (movement.type, movement.type_status, movement.amount_minor, movement.date) == (
        kind, ValueStatus.CONFIRMED, 2000, YESTERDAY)

    assert harness.execute(UndoGroupCommand(group_id=chosen.value.group_id), OWNER).is_success
    assert [m for m in harness.rows("movements") if m.lifecycle is Lifecycle.ACTIVE] == []


def test_pending_type_is_refused_from_the_system(harness: Harness) -> None:
    harness.set_mode(Mode.AUTOMATIC)
    pending = NewMovement(type=MovementType.EXPENSE, type_status=ValueStatus.PENDING, date=TODAY,
                          date_status=ValueStatus.CONFIRMED, amount_minor=2000, amount_status=ValueStatus.CONFIRMED)
    result = harness.execute(RegisterMovementsCommand(movements=[pending]), Context(Actor.SYSTEM, TriggerType.MESSAGE, "s"))
    assert not result.is_success
    assert harness.rows("movements") == []
