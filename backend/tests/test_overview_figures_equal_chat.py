"""FR-ANA-9, DL-119: the dashboard overview's figures (the `/api/analysis` routes it calls) equal what the assistant's
tools answer for the same question: this month, this month by category, and the last 6 months."""
from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal

import pytest

from app.agents.tools.turn_context import TurnContext
from app.domain.models.enums import Mode
from tests.conftest import ApiHarness


@pytest.mark.parametrize("persistence", ["csv", "sqlite"])
def test_overview_figures_equal_chat(api: ApiHarness, persistence: str) -> None:
    api.setup_owner(persistence)
    assert api.login(api.client).status_code == 200
    container = api.app.state.container
    facts = api_sync(container.messages.turn_facts()).value
    categories = {c["name"]: c["id"] for c in api.client.get("/api/categories").json()["categories"]}
    month_start = facts.today.replace(day=1)
    earlier = (month_start - dt.timedelta(days=40)).replace(day=10)
    for amount, day, category in (("12,50", facts.today, "Groceries"), ("4,50", facts.today, "Cleaning"),
                                  ("7,25", facts.today, None), ("30", earlier, "Groceries")):
        body = {"type": "expense", "amount": amount, "date": day.isoformat(), "note": f"bought {amount}"}
        if category:
            body["category_id"] = categories[category]
        assert api.client.post("/api/movements", json=body).status_code == 201

    trend = api.client.get("/api/analysis/compare?months=6").json()
    split = api.client.get(f"/api/analysis/spending?date_from={month_start}&date_to={facts.today}"
                           "&group_by=top_category").json()

    turn = TurnContext("overview-check", None, "how much", facts)
    tools = {t.name: t for t in container.tool_binder.tools_for(Mode.AUTOMATIC, turn)}
    said_trend = json.loads(api_sync(tools["compare_periods"].ainvoke({"months": 6})))
    said_split = json.loads(api_sync(tools["query_spending"].ainvoke(
        {"date_from": month_start.isoformat(), "date_to": facts.today.isoformat(), "group_by": "top_category"})))

    assert [r["amount_minor"] for r in trend["rows"]] == [minor(p["total"]) for p in said_trend["periods"]]
    assert trend["rows"][-1]["amount_minor"] == 2425, "this month, as the overview's headline shows it"
    assert {r["group"] or "unclassified": r["amount_minor"] for r in split["rows"]} \
        == {g["group"]: minor(g["total"]) for g in said_split["rows"]}


def minor(text: str) -> int:
    """The tool states amounts as decimal text in EUR; compared in cents, never as floats (rule 7)."""
    return int(Decimal(text) * 100)


def api_sync(awaitable):  # type: ignore[no-untyped-def]
    import asyncio
    return asyncio.run(awaitable)
