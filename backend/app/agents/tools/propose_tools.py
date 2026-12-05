from __future__ import annotations

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.agents.tools.tool_result import ToolResult
from app.agents.tools.turn_context import TurnContext
from app.application.operations.commands.catalog import CreateAccountCommand, CreateCategoryCommand
from app.application.operations.commands.classification import (
    CreateEquivalenceGroupCommand,
    DeleteEquivalenceGroupCommand,
    UpdateHintCommand,
)
from app.application.operations.operations_service import OperationsService
from app.domain.models.enums import AccountKind, CategoryKind


class ProposeAccountArgs(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: AccountKind = Field(description="bank, card, cash or other")
    identifier: str | None = Field(default=None, pattern=r"^\d{4}$",
                                   description="Only the last 4 digits of the card or account number, if the "
                                               "owner gives them. Receipts printing them then use this account.")


class ProposeCategoryArgs(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: CategoryKind = Field(default=CategoryKind.CATEGORY, description="category or tag")
    parent_id: str | None = Field(default=None, description="For a subcategory: the id of an active top-level "
                                                            "category from list_catalog.")


class ProposeHintArgs(BaseModel):
    merchant: str = Field(min_length=1, max_length=200, description="The shop as the owner names it.")
    category_id: str = Field(description="An active category id from list_catalog.")


class ProposeEquivalenceArgs(BaseModel):
    name: str = Field(min_length=1, max_length=80, description="e.g. 'Milk'")
    item_texts: list[str] = Field(min_length=2, max_length=50, description=(
        "Product texts exactly as printed on the owner's records (from get_record), e.g. 'LECHE ENTERA 1L'."))


class RemoveEquivalenceArgs(BaseModel):
    equivalence_group_id: str = Field(description="The group's id from list_catalog.")


class ProposeTools:
    """Structure the owner approves on a card, in every mode (agents.md §3, operations.md §2): accounts
    (FR-MOV-7), categories and tags (FR-CLS-2), a shop's usual category (FR-CLS-4), equivalence groups and
    their removal (FR-CLS-9). The operations layer makes each a proposal whatever the tool says."""

    def __init__(self, operations: OperationsService, results: ToolResult) -> None:
        self._operations = operations
        self._results = results

    def tools(self, turn: TurnContext) -> list[BaseTool]:
        async def run(command: object) -> str:
            return self._results.operation(await self._operations.execute(command, turn.operation_context()))

        async def propose_account(name: str, kind: AccountKind, identifier: str | None = None) -> str:
            # INV-10: the schema accepts the last 4 digits only, never a full number.
            return await run(CreateAccountCommand(account_name=name, kind=kind, identifier=identifier))

        async def propose_category(name: str, kind: CategoryKind = CategoryKind.CATEGORY,
                                   parent_id: str | None = None) -> str:
            return await run(CreateCategoryCommand(category_name=name, kind=kind, parent_id=parent_id))

        async def propose_hint(merchant: str, category_id: str) -> str:
            return await run(UpdateHintCommand(category_id=category_id, merchant=merchant))

        async def propose_equivalence_group(name: str, item_texts: list[str]) -> str:
            return await run(CreateEquivalenceGroupCommand(group_name=name, item_texts=list(item_texts)))

        async def propose_removing_equivalence_group(equivalence_group_id: str) -> str:
            return await run(DeleteEquivalenceGroupCommand(equivalence_group_id=equivalence_group_id))

        return [
            StructuredTool.from_function(
                coroutine=propose_account, name="propose_account", args_schema=ProposeAccountArgs,
                description="Propose a new account (e.g. Cash the first time cash is mentioned). "
                            "The owner approves it; it is never created directly."),
            StructuredTool.from_function(
                coroutine=propose_category, name="propose_category", args_schema=ProposeCategoryArgs,
                description="Propose a new category or tag the owner asks for. The owner approves it."),
            StructuredTool.from_function(
                coroutine=propose_hint, name="propose_hint", args_schema=ProposeHintArgs,
                description="Propose the usual category of a shop the owner states ('Amazon is mostly home "
                            "stuff'). It only shapes future suggestions; no record changes."),
            StructuredTool.from_function(
                coroutine=propose_equivalence_group, name="propose_equivalence_group",
                args_schema=ProposeEquivalenceArgs,
                description="Propose treating several product texts as one product, only when the owner says "
                            "so ('all my milk'). Never group products just because their names look alike."),
            StructuredTool.from_function(
                coroutine=propose_removing_equivalence_group, name="propose_removing_equivalence_group",
                args_schema=RemoveEquivalenceArgs,
                description="Propose removing an equivalence group the owner no longer wants."),
        ]
