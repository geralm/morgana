"""FR-ANA-8, DL-171: a custom calculation's result is charted with the values the sandbox printed, copied, never
added up or rounded (rule 2, FR-ANA-4). A result that does not hold whole numbers in the named columns is refused,
and nothing is attached."""
from __future__ import annotations

import json
from typing import Any

from app.agents.tools.python_tools import PythonTools
from app.agents.tools.tool_result import ToolResult
from app.agents.tools.turn_context import TurnContext
from app.application.conversation.message_service import TurnFacts
from app.domain.models.enums import Mode
from app.ports.sandbox import SandboxLimits, SandboxResult
from tests.conftest import TODAY, Harness


class PrintingSandbox:
    def __init__(self, printed: Any) -> None:
        self.printed = printed

    async def run(self, code: str, tables: dict[str, Any], limits: SandboxLimits | None = None) -> SandboxResult:
        return SandboxResult(ok=True, result=self.printed, stdout="")


def _chart(harness: Harness, printed: Any, **chart: Any) -> tuple[dict[str, Any], TurnContext]:
    turn = TurnContext("calc-message", None, "spending by weekday, as a chart", TurnFacts(Mode.PILOT, "EUR", TODAY, None))
    [run_python] = PythonTools(harness.container.query_engine, PrintingSandbox(printed), ToolResult()).tools(turn)
    make_chart = {t.name: t for t in harness.container.tool_binder.tools_for(Mode.PILOT, turn)}["make_chart"]
    ran = json.loads(harness.sync(run_python.ainvoke({
        "tables": [{"table": "movements"}], "code": "print(1)", "method": "Spending by weekday."})))
    said = json.loads(harness.sync(make_chart.ainvoke({"result_ref": ran["result_ref"], "title": "By weekday", **chart})))
    return said, turn


def test_sandbox_result_charted_as_given(harness: Harness) -> None:
    for amount in (1200, 350, None):
        assert harness.register(harness.OWNER, amount=amount).is_success
    rows = [{"weekday": "Mon", "amount_minor": 1200}, {"weekday": "Tue", "amount_minor": 350},
            {"weekday": None, "amount_minor": 0}]

    said, turn = _chart(harness, rows, label_column="weekday", value_column="amount_minor")

    assert said["status"] == "attached"
    [chart] = [a for a in turn.outputs.attachments if a["type"] == "chart"]
    assert chart["labels"] == ["Mon", "Tue", None] and chart["values"] == [1200, 350, 0]
    assert (chart["unit"], chart["currency"], chart["basis"], chart["pending"]) == ("money", "EUR", "custom", 1)

    _, turn = _chart(harness, {"Mon": 3, "Tue": 1}, unit="count")
    [chart] = [a for a in turn.outputs.attachments if a["type"] == "chart"]
    assert (chart["labels"], chart["values"], chart["currency"]) == (["Mon", "Tue"], [3, 1], None)


def test_sandbox_result_that_cannot_be_charted_is_refused(harness: Harness) -> None:
    for printed, chart in (([{"weekday": "Mon", "amount_minor": 1200}], {"label_column": "day", "value_column": "amount_minor"}),
                           ([{"weekday": "Mon", "share": 0.25}], {"label_column": "weekday", "value_column": "share"}),
                           (1200, {})):
        said, turn = _chart(harness, printed, **chart)

        assert said["status"] == "failed" and said["code"] == "not_chartable"
        assert [a for a in turn.outputs.attachments if a["type"] == "chart"] == []
