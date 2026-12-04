from __future__ import annotations

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.agents.tools.tool_result import ToolResult
from app.agents.tools.turn_context import TurnContext
from app.application.operations.commands.intake import SubmitPlanCommand
from app.application.operations.operations_service import OperationsService


class PlanStepArg(BaseModel):
    description: str = Field(min_length=1, max_length=500)


class SubmitPlanArgs(BaseModel):
    summary: str = Field(min_length=1, max_length=1000)
    steps: list[PlanStepArg] = Field(min_length=1, max_length=50)


class PlanTools:
    """`submit_plan` (Planning Mode only). Stored now; plan cards and execution arrive in Epic 10."""

    def __init__(self, operations: OperationsService, results: ToolResult) -> None:
        self._operations = operations
        self._results = results

    def tools(self, turn: TurnContext) -> list[BaseTool]:
        async def submit_plan(summary: str, steps: list[PlanStepArg]) -> str:
            return self._results.operation(await self._operations.execute(
                SubmitPlanCommand(message_id=turn.message_id, summary=summary,
                                  steps=[{"description": s.description} for s in steps]),
                turn.operation_context()))

        return [StructuredTool.from_function(
            coroutine=submit_plan, name="submit_plan", args_schema=SubmitPlanArgs,
            description="Submit a plan of the changes the user wants. Nothing is changed in Planning Mode.")]
