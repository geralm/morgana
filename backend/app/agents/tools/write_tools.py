from __future__ import annotations

import datetime as dt
from typing import Literal

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.agents.tools.tool_result import ToolResult
from app.agents.tools.turn_context import TurnContext
from app.application.operations.commands.movements import (
    EditFieldsCommand,
    LinkCommand,
    NewEvidence,
    NewMovement,
    RegisterMovementsCommand,
    RestoreCommand,
    SoftDeleteCommand,
    UnlinkCommand,
)
from app.application.operations.commands.classification import Classification, ClassifyCommand
from app.application.operations.commands.undo import UndoGroupCommand
from app.application.operations.operations_service import OperationsService
from app.application.query.movement_queries import MovementQueries
from app.domain.rules.number_text import NumberText
from app.domain.models.enums import AccountSource, EvidenceKind, LinkKind, MovementType, ValueSource, ValueStatus
from app.shared.money_parser import MoneyParser
from app.shared.result import ErrorDetail, ErrorType, Result
from app.shared.text_normalizer import TextNormalizer


class MovementArg(BaseModel):
    type: MovementType | Literal["unclear"] = Field(description=(
        "expense, income, transfer, refund or reimbursement; 'unclear' when the message does not say whether money "
        "was spent or received (e.g. 'twenty… yesterday'): a card asks the owner and nothing is registered yet"))
    amount: str | None = Field(default=None, description="Amount in the home currency as digits, e.g. '12' or "
                                                         "'12.50'. Null if the user did not say it.")
    date: dt.date | None = Field(default=None, description="YYYY-MM-DD. Null means the day of the message.")
    merchant: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=500)
    account: str | None = Field(default=None, description="Account name if the user named one; null = default.")
    counter_account: str | None = Field(default=None, description="Transfers only: the account money goes to.")
    separate_from: list[str] = Field(default_factory=list, max_length=10, description=(
        "Ids of movements the owner said this is NOT the same purchase as (e.g. 'those are two different "
        "lunches'). It is registered separately and never matched with them again."))
    links_to: list[str] = Field(default_factory=list, max_length=10, description=(
        "Refunds and reimbursements only: ids of the expense(s) it is for, from find_candidates. One id links "
        "it; several ids make a card asking the owner which one."))
    category_id: str | None = Field(default=None, description=(
        "Expenses: the category you suggest, an active id from list_catalog. Only a suggestion: the owner "
        "confirms it on a card. Null if unsure."))


class ClassificationArg(BaseModel):
    record_type: Literal["item", "movement"] = Field(description="item: a product line; movement: a movement "
                                                                 "without products")
    record_id: str
    category_id: str | None = Field(default=None, description="An active category id from list_catalog; null "
                                                              "leaves the category unchanged.")
    tag_ids: list[str] | None = Field(default=None, max_length=10, description="Active tag ids; [] removes "
                                                                               "every tag; null leaves tags.")
    owner_said: bool = Field(default=False, description="True only when the owner stated this category or "
                                                        "these tags in this message.")


class ClassifyArgs(BaseModel):
    classifications: list[ClassificationArg] = Field(min_length=1, max_length=50)


class RegisterArgs(BaseModel):
    movements: list[MovementArg] = Field(min_length=1, max_length=20)


class EditArgs(BaseModel):
    movement_id: str
    amount: str | None = None
    date: dt.date | None = None
    merchant: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=500)


class EditItemArgs(BaseModel):
    item_id: str
    line_total: str | None = Field(default=None, description="The line's price as digits, e.g. '2.50'.")
    unit_price: str | None = None
    quantity: str | None = Field(default=None, description="As digits, e.g. '2' or '0.5'.")


class IdsArgs(BaseModel):
    movement_ids: list[str] = Field(min_length=1, max_length=100)


class MatchingArgs(BaseModel):
    date_from: dt.date | None = Field(default=None, description="First day included, YYYY-MM-DD.")
    date_to: dt.date | None = Field(default=None, description="Last day included, YYYY-MM-DD.")
    type: MovementType | None = Field(default=None, description="Only this type; null = every type.")


class UndoArgs(BaseModel):
    group_id: str


class LinkArgs(BaseModel):
    kind: LinkKind = Field(description="refund_of or reimbursement_of")
    from_movement_id: str = Field(description="The refund or reimbursement (already registered).")
    to_movement_id: str = Field(description="The expense it belongs to.")


class UnlinkArgs(BaseModel):
    link_id: str


class WriteTools:
    """`register_movements`, `edit_fields`, `soft_delete`, `restore`, `undo_group` (agents.md §3).

    Bound in Pilot and Automatic only. Every call goes through `OperationsService` as the agent,
    which turns it into a proposal in Pilot and checks the mode again (rule 3).
    """

    def __init__(self, operations: OperationsService, money: MoneyParser, normalizer: TextNormalizer,
                 results: ToolResult, movements: MovementQueries) -> None:
        self._movements = movements
        self._operations = operations
        self._money = money
        self._normalizer = normalizer
        self._results = results

    def tools(self, turn: TurnContext) -> list[BaseTool]:
        async def register_movements(movements: list[MovementArg]) -> str:
            built: list[NewMovement] = []
            for arg in movements:
                movement = self._movement(arg, turn)
                if not movement.is_success:
                    return self._results.failure(movement.error_details)
                built.append(movement.value)
            return self._results.operation(await self._operations.execute(
                RegisterMovementsCommand(movements=built), turn.operation_context()))

        async def edit_fields(movement_id: str, amount: str | None = None, date: dt.date | None = None,
                              merchant: str | None = None, note: str | None = None) -> str:
            changes: dict[str, object] = {}
            if amount is not None:
                minor = self._money.to_minor(amount, turn.facts.home_currency)
                if not minor.is_success:
                    return self._results.failure(minor.error_details)
                changes["amount_minor"] = minor.value
            if date is not None:
                changes["date"] = date.isoformat()
            for name, value in (("merchant", merchant), ("note", note)):
                if value is not None:
                    changes[name] = value
            if not changes:
                return self._results.failure(ErrorDetail("invalid_input", "Say which field changes."))
            return self._results.operation(await self._operations.execute(
                EditFieldsCommand(record_type="movement", record_id=movement_id, changes=changes),
                turn.operation_context()))

        async def edit_item(item_id: str, line_total: str | None = None, unit_price: str | None = None,
                            quantity: str | None = None) -> str:
            """A product line's price or quantity the owner states, e.g. for a value a receipt left pending."""
            changes: dict[str, object] = {}
            for name, value in (("line_total_minor", line_total), ("unit_price_minor", unit_price)):
                if value is not None:
                    minor = self._money.to_minor(value, turn.facts.home_currency)
                    if not minor.is_success:
                        return self._results.failure(minor.error_details)
                    changes[name] = minor.value
            if quantity is not None:
                parsed = NumberText().read(quantity)
                if parsed.value is None or parsed.value <= 0:
                    return self._results.failure(ErrorDetail("invalid_input", "Write the quantity as digits, e.g. 2."))
                changes["quantity"] = str(parsed.value)
            if not changes:
                return self._results.failure(ErrorDetail("invalid_input", "Say which value changes."))
            return self._results.operation(await self._operations.execute(
                EditFieldsCommand(record_type="item", record_id=item_id, changes=changes), turn.operation_context()))

        async def classify(classifications: list[ClassificationArg]) -> str:
            # FR-CLS-7: the owner's words are user_stated (and teach a hint); otherwise the assistant's judgment.
            entries = [Classification(record_type=c.record_type, record_id=c.record_id, category_id=c.category_id,
                                      tag_ids=None if c.tag_ids is None else list(c.tag_ids),
                                      source=ValueSource.USER_STATED if c.owner_said else ValueSource.AGENT_JUDGMENT)
                       for c in classifications]
            return self._results.operation(await self._operations.execute(
                ClassifyCommand(classifications=entries), turn.operation_context()))

        async def soft_delete(movement_ids: list[str]) -> str:
            return self._results.operation(await self._operations.execute(
                SoftDeleteCommand(movement_ids=movement_ids), turn.operation_context()))

        async def delete_matching(date_from: dt.date | None = None, date_to: dt.date | None = None,
                                  type: MovementType | None = None) -> str:
            # FR-EDT-6, DL-105: every match in one soft delete, so it is one group with one summary and one undo
            if date_from is None and date_to is None:
                return self._results.failure(ErrorDetail("invalid_input", "Give the period to delete.", {}))
            ids = await self._movements.ids_matching(date_from, date_to, type)
            if not ids.is_success:
                return self._results.failure(ids.error_details)
            if not ids.value:
                return self._results.dump({"status": "no_change", "matched": 0})
            return self._results.operation(await self._operations.execute(
                SoftDeleteCommand(movement_ids=ids.value), turn.operation_context()))

        async def restore(movement_ids: list[str]) -> str:
            return self._results.operation(await self._operations.execute(
                RestoreCommand(movement_ids=movement_ids), turn.operation_context()))

        async def undo_group(group_id: str) -> str:
            return self._results.operation(await self._operations.execute(
                UndoGroupCommand(group_id=group_id), turn.operation_context()))

        async def link(kind: LinkKind, from_movement_id: str, to_movement_id: str) -> str:
            # VAL-2: over the expense's amount becomes a proposal for the owner (DL-8)
            return self._results.operation(await self._operations.execute(
                LinkCommand(kind=kind, from_movement_id=from_movement_id, to_movement_id=to_movement_id),
                turn.operation_context()))

        async def unlink(link_id: str) -> str:
            return self._results.operation(await self._operations.execute(
                UnlinkCommand(link_id=link_id), turn.operation_context()))

        return [
            StructuredTool.from_function(
                coroutine=register_movements, name="register_movements", args_schema=RegisterArgs,
                description="Register expenses, income, transfers, refunds or reimbursements the user states. "
                            "If an account the user names does not exist, this fails with account_missing: "
                            "propose the account instead and do not register."),
            StructuredTool.from_function(
                coroutine=edit_fields, name="edit_fields", args_schema=EditArgs,
                description="Correct a movement's amount, date, merchant or note."),
            StructuredTool.from_function(
                coroutine=edit_item, name="edit_item", args_schema=EditItemArgs,
                description="Set a product line's price, unit price or quantity the owner states (e.g. a value "
                            "a receipt left pending). Find the item id with get_record."),
            StructuredTool.from_function(
                coroutine=classify, name="classify", args_schema=ClassifyArgs,
                description="Set the category or tags of product lines (items from get_record) or of a movement "
                            "without products. Only ids from list_catalog."),
            StructuredTool.from_function(
                coroutine=soft_delete, name="soft_delete", args_schema=IdsArgs,
                description="Delete movements (they can be restored or undone)."),
            StructuredTool.from_function(
                coroutine=delete_matching, name="delete_matching", args_schema=MatchingArgs,
                description=("Delete every movement in a period (optionally of one type) as one operation, e.g. "
                             "'delete everything from March'. The result has the count, total, user-reviewed count "
                             "and links removed; one undo restores them all.")),
            StructuredTool.from_function(
                coroutine=restore, name="restore", args_schema=IdsArgs,
                description="Restore deleted movements."),
            StructuredTool.from_function(
                coroutine=undo_group, name="undo_group", args_schema=UndoArgs,
                description="Undo a whole earlier change by its group_id."),
            StructuredTool.from_function(
                coroutine=link, name="link", args_schema=LinkArgs,
                description="Link an already registered refund or reimbursement to its expense. For a new one, "
                            "use register_movements with links_to instead."),
            StructuredTool.from_function(
                coroutine=unlink, name="unlink", args_schema=UnlinkArgs,
                description="Remove a link between a refund or reimbursement and an expense (get_record shows links)."),
        ]

    def _movement(self, arg: MovementArg, turn: TurnContext) -> Result[NewMovement, ErrorDetail]:
        amount_minor: int | None = None
        if arg.amount is not None:
            parsed = self._money.to_minor(arg.amount, turn.facts.home_currency)
            if not parsed.is_success:
                return parsed
            amount_minor = parsed.value
        account_id, account_source = None, AccountSource.DEFAULT
        if arg.account:
            found = self._account(arg.account, turn)
            if not found.is_success:
                return found
            account_id, account_source = found.value, AccountSource.USER_STATED
        counter_id: str | None = None
        unclear = arg.type == "unclear"
        kind = MovementType.EXPENSE if unclear else arg.type   # FR-EXT-5: never stored; the card asks the type
        if kind is MovementType.TRANSFER and arg.counter_account:
            found = self._account(arg.counter_account, turn)
            if not found.is_success:
                return found
            counter_id = found.value
        return Result.ok(NewMovement(
            type=kind, type_status=ValueStatus.PENDING if unclear else ValueStatus.CONFIRMED,
            date=arg.date or turn.facts.today, date_status=ValueStatus.CONFIRMED,   # DL-46
            amount_minor=amount_minor,
            amount_status=ValueStatus.CONFIRMED if amount_minor is not None else ValueStatus.PENDING,   # FR-EXT-4
            original_amount_text=arg.amount, account_id=account_id, account_source=account_source,
            counter_account_id=counter_id, merchant=arg.merchant,
            merchant_status=ValueStatus.CONFIRMED if arg.merchant else None, note=arg.note,
            suggested_category_id=arg.category_id if kind is MovementType.EXPENSE else None,   # DL-75
            separate_override=bool(arg.separate_from), separate_from=list(arg.separate_from),   # FR-DUP-3, DL-65
            links_to=list(arg.links_to),                                                         # FR-MOV-2/3
            evidence=[NewEvidence(document_id=turn.document_id, kind=turn.evidence_kind, field="*",
                                  source_text=turn.text)] if turn.document_id else []))

    def _account(self, name: str, turn: TurnContext) -> Result[str, ErrorDetail]:
        wanted = self._normalizer.normalize(name)
        for account_name, account_id in turn.facts.accounts.items():
            if self._normalizer.normalize(account_name) == wanted:
                return Result.ok(account_id)
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
            "account_missing", f"There is no account called {name!r}. Propose it with propose_account; "
                               "do not register until the owner approves it (DL-43).",
            {"account": name, "existing": sorted(turn.facts.accounts)}))
