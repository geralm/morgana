from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from app.agents.tools.propose_tools import ProposeAccountArgs, ProposeCategoryArgs
from app.agents.tools.turn_context import TurnContext
from app.application.operations.commands.catalog import CreateAccountCommand, CreateCategoryCommand
from app.application.operations.commands.classification import Classification, ClassifyCommand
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
from app.application.operations.commands.undo import UndoGroupCommand
from app.application.query.movement_queries import MovementQueries
from app.domain.models.enums import AccountSource, LinkKind, MovementType, ValueSource, ValueStatus
from app.domain.rules.number_text import NumberText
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


class WriteCommandFactory:
    """Turns a write tool's arguments into the exact operation command (rule 4: the same parsing everywhere). The write
    tools execute what it builds; Planning Mode stores it as a plan step instead (FR-MOD-2, FR-MOD-3)."""

    SCHEMAS: dict[str, type[BaseModel]] = {
        "register_movements": RegisterArgs, "edit_fields": EditArgs, "edit_item": EditItemArgs,
        "classify": ClassifyArgs, "soft_delete": IdsArgs, "delete_matching": MatchingArgs, "restore": IdsArgs,
        "undo_group": UndoArgs, "link": LinkArgs, "unlink": UnlinkArgs,
        "propose_account": ProposeAccountArgs, "propose_category": ProposeCategoryArgs,
    }

    def __init__(self, money: MoneyParser, normalizer: TextNormalizer, movements: MovementQueries) -> None:
        self._money = money
        self._normalizer = normalizer
        self._movements = movements

    def parse(self, tool: str, args: dict[str, Any]) -> Result[BaseModel, ErrorDetail]:
        schema = self.SCHEMAS.get(tool)
        if schema is None:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", f"{tool!r} is not a change a plan can hold.", {"tools": sorted(self.SCHEMAS)}))
        try:
            return Result.ok(schema.model_validate(args))
        except ValidationError as error:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", f"Invalid arguments for {tool}.", {"errors": error.errors(include_url=False,
                                                                                          include_input=False)}))

    async def build(self, tool: str, args: BaseModel, turn: TurnContext) -> Result[Any, ErrorDetail]:
        return await getattr(self, "_" + tool)(args, turn)

    async def _register_movements(self, args: RegisterArgs, turn: TurnContext) -> Result[Any, ErrorDetail]:
        built: list[NewMovement] = []
        for arg in args.movements:
            movement = self._movement(arg, turn)
            if not movement.is_success:
                return movement.propagate()
            built.append(movement.value)
        return Result.ok(RegisterMovementsCommand(movements=built))

    async def _edit_fields(self, args: EditArgs, turn: TurnContext) -> Result[Any, ErrorDetail]:
        changes: dict[str, object] = {}
        if args.amount is not None:
            minor = self._money.to_minor(args.amount, turn.facts.home_currency)
            if not minor.is_success:
                return minor.propagate()
            changes["amount_minor"] = minor.value
        if args.date is not None:
            changes["date"] = args.date.isoformat()
        for name, value in (("merchant", args.merchant), ("note", args.note)):
            if value is not None:
                changes[name] = value
        if not changes:
            return self._invalid("Say which field changes.")
        return Result.ok(EditFieldsCommand(record_type="movement", record_id=args.movement_id, changes=changes))

    async def _edit_item(self, args: EditItemArgs, turn: TurnContext) -> Result[Any, ErrorDetail]:
        """A product line's price or quantity the owner states, e.g. for a value a receipt left pending."""
        changes: dict[str, object] = {}
        for name, value in (("line_total_minor", args.line_total), ("unit_price_minor", args.unit_price)):
            if value is not None:
                minor = self._money.to_minor(value, turn.facts.home_currency)
                if not minor.is_success:
                    return minor.propagate()
                changes[name] = minor.value
        if args.quantity is not None:
            parsed = NumberText().read(args.quantity)
            if parsed.value is None or parsed.value <= 0:
                return self._invalid("Write the quantity as digits, e.g. 2.")
            changes["quantity"] = str(parsed.value)
        if not changes:
            return self._invalid("Say which value changes.")
        return Result.ok(EditFieldsCommand(record_type="item", record_id=args.item_id, changes=changes))

    async def _classify(self, args: ClassifyArgs, turn: TurnContext) -> Result[Any, ErrorDetail]:
        # FR-CLS-7: the owner's words are user_stated (and teach a hint); otherwise the assistant's judgment.
        return Result.ok(ClassifyCommand(classifications=[
            Classification(record_type=c.record_type, record_id=c.record_id, category_id=c.category_id,
                           tag_ids=None if c.tag_ids is None else list(c.tag_ids),
                           source=ValueSource.USER_STATED if c.owner_said else ValueSource.AGENT_JUDGMENT)
            for c in args.classifications]))

    async def _soft_delete(self, args: IdsArgs, turn: TurnContext) -> Result[Any, ErrorDetail]:
        return Result.ok(SoftDeleteCommand(movement_ids=list(args.movement_ids)))

    async def _delete_matching(self, args: MatchingArgs, turn: TurnContext) -> Result[Any, ErrorDetail]:
        # FR-EDT-6, DL-105: every match in one soft delete, so it is one group with one summary and one undo
        if args.date_from is None and args.date_to is None:
            return self._invalid("Give the period to delete.")
        ids = await self._movements.ids_matching(args.date_from, args.date_to, args.type)
        if not ids.is_success:
            return ids.propagate()
        if not ids.value:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("nothing_matches", "No movement matches."))
        return Result.ok(SoftDeleteCommand(movement_ids=ids.value))

    async def _restore(self, args: IdsArgs, turn: TurnContext) -> Result[Any, ErrorDetail]:
        return Result.ok(RestoreCommand(movement_ids=list(args.movement_ids)))

    async def _undo_group(self, args: UndoArgs, turn: TurnContext) -> Result[Any, ErrorDetail]:
        return Result.ok(UndoGroupCommand(group_id=args.group_id))

    async def _link(self, args: LinkArgs, turn: TurnContext) -> Result[Any, ErrorDetail]:
        # VAL-2: over the expense's amount becomes a proposal for the owner (DL-8)
        return Result.ok(LinkCommand(kind=args.kind, from_movement_id=args.from_movement_id,
                                     to_movement_id=args.to_movement_id))

    async def _unlink(self, args: UnlinkArgs, turn: TurnContext) -> Result[Any, ErrorDetail]:
        return Result.ok(UnlinkCommand(link_id=args.link_id))

    async def _propose_account(self, args: ProposeAccountArgs, turn: TurnContext) -> Result[Any, ErrorDetail]:
        # INV-10: the schema accepts the last 4 digits only, never a full number.
        return Result.ok(CreateAccountCommand(account_name=args.name, kind=args.kind, identifier=args.identifier))

    async def _propose_category(self, args: ProposeCategoryArgs, turn: TurnContext) -> Result[Any, ErrorDetail]:
        return Result.ok(CreateCategoryCommand(category_name=args.name, kind=args.kind, parent_id=args.parent_id))

    @staticmethod
    def _invalid(message: str) -> Result[Any, ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", message))

    def _movement(self, arg: MovementArg, turn: TurnContext) -> Result[NewMovement, ErrorDetail]:
        amount_minor: int | None = None
        if arg.amount is not None:
            parsed = self._money.to_minor(arg.amount, turn.facts.home_currency)
            if not parsed.is_success:
                return parsed.propagate()
            amount_minor = parsed.value
        account_id, account_source = None, AccountSource.DEFAULT
        if arg.account:
            found = self._account(arg.account, turn)
            if not found.is_success:
                return found.propagate()
            account_id, account_source = found.value, AccountSource.USER_STATED
        counter_id: str | None = None
        unclear = arg.type == "unclear"
        kind = MovementType.EXPENSE if unclear else arg.type   # FR-EXT-5: never stored; the card asks the type
        if kind is MovementType.TRANSFER and arg.counter_account:
            found = self._account(arg.counter_account, turn)
            if not found.is_success:
                return found.propagate()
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
