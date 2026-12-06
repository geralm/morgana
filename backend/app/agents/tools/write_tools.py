from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, StructuredTool

from app.agents.tools.tool_result import ToolResult
from app.agents.tools.turn_context import TurnContext
from app.agents.tools.write_command_factory import WriteCommandFactory
from app.application.operations.operations_service import OperationsService


class WriteTools:
    """`register_movements`, `edit_fields`, `edit_item`, `classify`, `soft_delete`, `delete_matching`, `restore`,
    `undo_group`, `link`, `unlink` (agents.md §3).

    Bound in Pilot and Automatic only. Each builds its command with `WriteCommandFactory` and runs it through
    `OperationsService` as the agent, which turns it into a proposal in Pilot and checks the mode again (rule 3).
    """

    DESCRIPTIONS = {
        "register_movements": ("Register expenses, income, transfers, refunds or reimbursements the user states. "
                               "If an account the user names does not exist, this fails with account_missing: "
                               "propose the account instead and do not register."),
        "edit_fields": "Correct a movement's amount, date, merchant or note.",
        "edit_item": ("Set a product line's price, unit price or quantity the owner states (e.g. a value "
                      "a receipt left pending). Find the item id with get_record."),
        "classify": ("Set the category or tags of product lines (items from get_record) or of a movement "
                     "without products. Only ids from list_catalog."),
        "soft_delete": "Delete movements (they can be restored or undone).",
        "delete_matching": ("Delete every movement in a period (optionally of one type) as one operation, e.g. "
                            "'delete everything from March'. The result has the count, total, user-reviewed count "
                            "and links removed; one undo restores them all."),
        "restore": "Restore deleted movements.",
        "undo_group": "Undo a whole earlier change by its group_id.",
        "link": ("Link an already registered refund or reimbursement to its expense. For a new one, "
                 "use register_movements with links_to instead."),
        "unlink": "Remove a link between a refund or reimbursement and an expense (get_record shows links).",
    }

    def __init__(self, operations: OperationsService, factory: WriteCommandFactory, results: ToolResult) -> None:
        self._operations = operations
        self._factory = factory
        self._results = results

    def tools(self, turn: TurnContext) -> list[BaseTool]:
        return [self._tool(name, description, turn) for name, description in self.DESCRIPTIONS.items()]

    def _tool(self, name: str, description: str, turn: TurnContext) -> BaseTool:
        schema = self._factory.SCHEMAS[name]

        async def run(**kwargs: Any) -> str:
            command = await self._factory.build(name, schema(**kwargs), turn)
            if not command.is_success:
                if command.error_details.code == "nothing_matches":
                    return self._results.dump({"status": "no_change", "matched": 0})
                return self._results.failure(command.error_details)
            return self._results.operation(await self._operations.execute(command.value, turn.operation_context()))

        return StructuredTool.from_function(coroutine=run, name=name, args_schema=schema, description=description)
