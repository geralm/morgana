from __future__ import annotations

from typing import Any

from app.agents.ingestion.ingestion_graph import IngestionOutcome
from app.agents.tools.turn_context import TurnContext
from app.application.operations.commands.command_serializer import CommandSerializer
from app.application.operations.commands.intake import SubmitPlanCommand
from app.application.operations.operations_service import OperationsService
from app.shared.money_parser import MoneyParser


class FilePlan:
    """Files sent in Planning Mode (AC-8, DL-115): ingestion stops before writing and returns the registration it would
    run; that becomes the first steps of the turn's plan. When the assistant submits no plan, this submits one with a
    fixed summary, so a receipt always ends in a plan card whatever the model did. Nothing financial is written."""

    def __init__(self, operations: OperationsService, serializer: CommandSerializer, money: MoneyParser) -> None:
        self._operations = operations
        self._serializer = serializer
        self._money = money

    def steps(self, outcomes: list[IngestionOutcome], currency: str) -> list[dict[str, Any]]:
        return [{"command": self._serializer.to_json(command), "description": self._line(command, currency),
                 "depends_on": [], "from_file": True}
                for outcome in outcomes for command in outcome.planned_commands]

    async def ensure(self, turn: TurnContext) -> None:
        steps = turn.outputs.planned_steps
        if not steps or turn.outputs.plan_id is not None:
            return
        count = sum(len(s["command"].get("movements") or []) for s in steps)
        summary = f"Register {count} receipt{'s' if count != 1 else ''}: " + "; ".join(
            s["description"].removeprefix("Register ") for s in steps)
        result = await self._operations.execute(SubmitPlanCommand(message_id=turn.message_id, summary=summary,
                                                                  steps=steps), turn.operation_context())
        if result.is_success:
            turn.outputs.plan_id = result.value.details.get("plan_id")

    def _line(self, command: Any, currency: str) -> str:
        parts = []
        for movement in command.movements:
            amount = self._money.to_text(movement.amount_minor, currency) if movement.amount_minor is not None else None
            shown = f"{amount.value} {currency}" if amount is not None and amount.is_success else "amount not read"
            items = f" ({len(movement.items)} products)" if movement.items else ""
            parts.append(f"{movement.merchant or movement.type.value} {shown}{items}")
        return "Register " + ", ".join(parts)
