"""The same question in chat and through the API gives the same figures for the same data version (FR-ANA-9,
NFR-4): the assistant's tools and the analysis routes call one QueryEngine."""
from __future__ import annotations

import asyncio
import datetime as dt
import json

import pytest

from app.agents.tools.turn_context import TurnContext
from app.application.conversation.message_service import TurnFacts
from app.application.operations.commands.classification import Classification, ClassifyCommand
from app.application.operations.commands.movements import NewItem, NewMovement, RegisterMovementsCommand
from app.application.operations.context import Context
from app.domain.models.enums import Actor, Mode, MovementType, TriggerType, ValueStatus
from app.domain.models.filter import Filter

C, P = ValueStatus.CONFIRMED, ValueStatus.PENDING
OWNER = Context(Actor.USER_CHAT, TriggerType.MESSAGE, "owner-message")
DAY = dt.date(2026, 11, 20)


def _seed(container) -> None:  # type: ignore[no-untyped-def]
    lines = [NewItem(original_text="LECHE", line_total_minor=95, line_total_status=C),
             NewItem(original_text="DETERGENTE", line_total_minor=450, line_total_status=C),
             NewItem(original_text="HUEVOS", line_total_status=P)]
    shop = NewMovement(type=MovementType.EXPENSE, date=DAY, date_status=C, amount_minor=774, amount_status=C,
                       merchant="Mercadona", merchant_status=C, items=lines)
    lunch = NewMovement(type=MovementType.EXPENSE, date=DAY, date_status=C, amount_minor=1200, amount_status=C,
                        merchant="Bar Pepe", merchant_status=C)

    async def run() -> None:
        assert (await container.operations.execute(RegisterMovementsCommand(movements=[shop, lunch]), OWNER)).is_success
        async with container.unit_of_work_factory.read() as uow:
            items = (await uow.items.find(Filter.all())).value
            categories = {c.name: c.id for c in (await uow.categories.find(Filter.all())).value}
        texts = {"LECHE": "Groceries", "DETERGENTE": "Cleaning"}
        assert (await container.operations.execute(ClassifyCommand(classifications=[
            Classification(record_type="item", record_id=i.id, category_id=categories[texts[i.original_text]])
            for i in items if i.original_text in texts]), OWNER)).is_success
    asyncio.run(run())


def _chart(container, tool: str, args: dict) -> dict:  # type: ignore[no-untyped-def, type-arg]
    """Ask through the assistant's tool, then chart its result: the chart carries the engine's minor units."""
    turn = TurnContext("m1", None, "q", TurnFacts(Mode.PLANNING, "EUR", DAY, None))
    tools = {t.name: t for t in container.tool_binder.tools_for(Mode.PLANNING, turn)}

    async def run() -> None:
        found = json.loads(await tools[tool].ainvoke(args))
        attached = json.loads(await tools["make_chart"].ainvoke({"result_ref": found["result_ref"], "title": "t"}))
        assert attached["status"] == "attached"
    asyncio.run(run())
    return turn.outputs.attachments[0]


@pytest.mark.parametrize("persistence", ["csv", "sqlite"])
def test_spending_and_rank_agree_in_chat_and_api(api, persistence: str) -> None:  # type: ignore[no-untyped-def]
    api.setup_owner(persistence)
    assert api.login(api.client).status_code == 200
    container = api.app.state.container
    _seed(container)

    chat = _chart(container, "query_spending", {"date_from": str(DAY), "date_to": str(DAY), "group_by": "category"})
    http = api.client.get(f"/api/analysis/spending?date_from={DAY}&date_to={DAY}&group_by=category").json()
    assert chat["labels"] == [r["group"] for r in http["rows"]]
    assert chat["values"] == [r["amount_minor"] for r in http["rows"]]
    assert (chat["basis"], chat["pending"], chat["data_version"]) == (
        http["basis"], http["excluded_pending"]["count"], http["data_version"])
    assert http["excluded_pending"]["count"] == 1                                    # the unread HUEVOS line

    chat = _chart(container, "rank", {"by": "merchant", "metric": "amount"})
    http = api.client.get("/api/analysis/rank?by=merchant&metric=amount").json()
    assert chat["labels"] == [r["key"] for r in http["rows"]] == ["Bar Pepe", "Mercadona"]
    assert chat["values"] == [r["amount_minor"] for r in http["rows"]]
    assert chat["data_version"] == http["data_version"]
