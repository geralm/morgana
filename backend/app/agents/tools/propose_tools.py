from __future__ import annotations

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.agents.tools.tool_result import ToolResult
from app.agents.tools.turn_context import TurnContext
from app.application.operations.commands.catalog import CreateAccountCommand
from app.application.operations.operations_service import OperationsService
from app.domain.models.enums import AccountKind


class ProposeAccountArgs(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: AccountKind = Field(description="bank, card, cash or other")
    identifier: str | None = Field(default=None, pattern=r"^\d{4}$",
                                   description="Only the last 4 digits of the card or account number, if the "
                                               "owner gives them. Receipts printing them then use this account.")


class ProposeTools:
    """`propose_account` (FR-MOV-7): always a proposal for the owner, in every mode."""

    def __init__(self, operations: OperationsService, results: ToolResult) -> None:
        self._operations = operations
        self._results = results

    def tools(self, turn: TurnContext) -> list[BaseTool]:
        async def propose_account(name: str, kind: AccountKind, identifier: str | None = None) -> str:
            # INV-10: the schema accepts the last 4 digits only, never a full number.
            return self._results.operation(await self._operations.execute(
                CreateAccountCommand(account_name=name, kind=kind, identifier=identifier), turn.operation_context()))

        return [StructuredTool.from_function(
            coroutine=propose_account, name="propose_account", args_schema=ProposeAccountArgs,
            description="Propose a new account (e.g. Cash the first time cash is mentioned). "
                        "The owner approves it; it is never created directly.")]
