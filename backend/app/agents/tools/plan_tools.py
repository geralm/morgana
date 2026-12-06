from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.agents.tools.tool_result import ToolResult
from app.agents.tools.turn_context import TurnContext
from app.agents.tools.write_command_factory import WriteCommandFactory
from app.application.operations.commands.command_serializer import CommandSerializer
from app.application.operations.commands.intake import SubmitPlanCommand
from app.application.operations.operations_service import OperationsService


class PlanStepArg(BaseModel):
    tool: str = Field(description=("The change, named as the tool that would make it: register_movements, edit_fields, "
                                   "edit_item, classify, soft_delete, delete_matching, restore, undo_group, link, "
                                   "unlink, propose_account or propose_category."))
    args: dict[str, Any] = Field(description="That tool's arguments, exactly as you would pass them.")
    description: str = Field(min_length=1, max_length=300, description="One short line the owner reads.")
    depends_on: list[str] = Field(default_factory=list, max_length=20, description=(
        "Ids of earlier steps this one needs (your steps are s1, s2, … in order; a file's registration steps are f1, "
        "f2, …); it is skipped if one of them cannot run."))


class SubmitPlanArgs(BaseModel):
    summary: str = Field(min_length=1, max_length=1000)
    steps: list[PlanStepArg] = Field(min_length=1, max_length=50)
    plan_id: str | None = Field(default=None, description="To revise a plan the owner answered: its id.")


class PlanTools:
    """`submit_plan` (Planning Mode only, agents.md §3). Each step is built into the exact operation command the write
    tool would run (WriteCommandFactory), so the plan runs as written (FR-MOD-3); nothing is changed now."""

    def __init__(self, operations: OperationsService, factory: WriteCommandFactory, serializer: CommandSerializer,
                 results: ToolResult) -> None:
        self._operations = operations
        self._factory = factory
        self._serializer = serializer
        self._results = results

    async def steps(self, steps: list[PlanStepArg], turn: TurnContext) -> tuple[list[dict[str, Any]] | None, str | None]:
        """The steps as stored commands, or the failure to give back to the model."""
        built: list[dict[str, Any]] = []
        for n, step in enumerate(steps, start=1):
            args = self._factory.parse(step.tool, step.args)
            command = await self._factory.build(step.tool, args.value, turn) if args.is_success else args
            if not command.is_success:
                detail = command.error_details
                return None, self._results.failure(type(detail)(detail.code, f"Step {n}: {detail.message}",
                                                                 detail.details))
            built.append({"command": self._serializer.to_json(command.value), "description": step.description,
                          "depends_on": list(step.depends_on)})
        return built, None

    def tools(self, turn: TurnContext) -> list[BaseTool]:
        async def submit_plan(summary: str, steps: list[PlanStepArg], plan_id: str | None = None) -> str:
            built, failure = await self.steps(steps, turn)
            if failure is not None:
                return failure
            plan = turn.outputs.planned_steps + (built or [])   # a receipt's would-be registration comes first (step 2)
            result = await self._operations.execute(
                SubmitPlanCommand(message_id=turn.message_id, summary=summary, steps=plan, plan_id=plan_id),
                turn.operation_context())
            if result.is_success:
                turn.outputs.plan_id = result.value.details.get("plan_id")
            return self._results.operation(result) if not result.is_success else self._results.dump({
                "status": "planned", "plan_id": turn.outputs.plan_id, "steps": result.value.details.get("steps"),
                "file_steps": result.value.details.get("file_steps"),
                "note": "Nothing was changed. The owner chooses on the plan card how to run it."})

        return [StructuredTool.from_function(
            coroutine=submit_plan, name="submit_plan", args_schema=SubmitPlanArgs,
            description=("Submit a plan of the changes the user wants, as the exact tool calls you would make. "
                         "Nothing is changed in Planning Mode; the owner runs it in Automatic or Pilot from a card."))]
