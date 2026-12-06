"""FR-ANA-3, DL-132, AD-14: `run_python` hands the engine's tables to the sandbox and, on success, stores a custom
calculation on the reply from what the tool was given (method, assumptions, code, left-out rows). A failed run
stores nothing and no calculation writes data. The sandbox is a stand-in: this checks the tool, not isolation."""
from __future__ import annotations

import json
from typing import Any

from app.agents.tools.python_tools import PythonTools
from app.agents.tools.tool_result import ToolResult
from app.agents.tools.turn_context import TurnContext
from app.application.conversation.message_service import TurnFacts
from app.domain.models.enums import Mode
from app.ports.sandbox import SandboxError, SandboxLimits, SandboxResult
from tests.conftest import TODAY, Harness

CODE = "import json\nprint(json.dumps({'median_minor': 1000}))"


class StandInSandbox:
    def __init__(self, answer: SandboxResult) -> None:
        self.answer = answer
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def run(self, code: str, tables: dict[str, Any], limits: SandboxLimits | None = None) -> SandboxResult:
        self.calls.append((code, tables))
        return self.answer


def _run(harness: Harness, sandbox: StandInSandbox) -> tuple[dict[str, Any], TurnContext]:
    turn = TurnContext("calc-message", None, "median?", TurnFacts(Mode.PILOT, "EUR", TODAY, None))
    [tool] = PythonTools(harness.container.query_engine, sandbox, ToolResult()).tools(turn)
    said = json.loads(harness.sync(tool.ainvoke({
        "tables": [{"table": "movements", "columns": ["amount_minor"]}], "code": CODE,
        "method": "Median of the expense amounts.", "assumptions": ["Expenses only."]})))
    return said, turn


def test_run_python_attaches_custom_calculation(harness: Harness) -> None:
    for amount in (500, 1000, 3000, None):
        assert harness.register(harness.OWNER, amount=amount).is_success
    sandbox = StandInSandbox(SandboxResult(ok=True, result={"median_minor": 1000}, stdout=""))
    said, turn = _run(harness, sandbox)

    assert said["status"] == "done" and said["result"] == {"median_minor": 1000}
    assert said["left_out_unread_values"] == {"movements": 1}
    [(code, tables)] = sandbox.calls
    assert code == CODE and sorted(r["amount_minor"] for r in tables["movements"]) == [500, 1000, 3000]
    assert turn.outputs.attachments == [{
        "type": "custom_calculation", "method": "Median of the expense amounts.", "assumptions": ["Expenses only."],
        "code": CODE, "tables": [{"table": "movements", "columns": ["amount_minor"]}], "rows": {"movements": 3},
        "left_out_pending": {"movements": 1}}]


def test_failed_run_stores_nothing_and_writes_nothing(harness: Harness) -> None:
    assert harness.register(harness.OWNER, amount=1000).is_success
    before = harness.snapshot()
    sandbox = StandInSandbox(SandboxResult(ok=False, result=None, stdout="", error=SandboxError.CODE_ERROR,
                                           detail="PermissionError: Not allowed outside the work directory: open"))
    said, turn = _run(harness, sandbox)

    assert said["status"] == "failed" and said["code"] == "code_error"
    assert turn.outputs.attachments == []
    assert harness.snapshot() == before
