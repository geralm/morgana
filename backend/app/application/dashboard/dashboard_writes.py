from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from app.application.operations.commands.bulk import BulkCommand
from app.application.operations.commands.catalog import CreateAccountCommand, UpdateAccountCommand
from app.application.operations.commands.classification import (
    Classification,
    ClassifyCommand,
    CreateEquivalenceGroupCommand,
    DeleteEquivalenceGroupCommand,
    UpdateEquivalenceGroupCommand,
)
from app.application.operations.commands.movements import (
    EditFieldsCommand,
    LinkCommand,
    NewItem,
    NewMovement,
    RegisterMovementsCommand,
    RestoreCommand,
    SetTypeCommand,
    SoftDeleteCommand,
    UnlinkCommand,
)
from app.application.operations.commands.undo import RevertRecordCommand
from app.application.operations.context import Context, OperationResult
from app.application.operations.operations_service import OperationsService
from app.domain.models.enums import AccountKind, AccountSource, Actor, LinkKind, MovementType, TriggerType, ValueStatus
from app.domain.models.filter import Filter
from app.domain.rules.line_total_check import LineTotalCheck
from app.domain.rules.number_text import NumberText
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.money_parser import MoneyParser
from app.shared.result import ErrorDetail, ErrorType, Result

_UNSET: Any = object()


@dataclass(frozen=True)
class MovementForm:
    """What the dashboard's movement form sends (FR-DSH-2). Amounts are text in the home currency ("12,50"),
    turned into minor units here (rule 7). In an edit, `None` leaves a field as it is."""

    type: MovementType | None = None
    amount: str | None = None
    date: dt.date | None = None
    merchant: str | None = None
    note: str | None = None
    account_id: str | None = None
    counter_account_id: str | None = None
    category_id: str | None = None
    tag_ids: list[str] | None = None


@dataclass
class _ItemValues:
    """A product-line edit, read (DL-154): the changes, emptied fields, problems per field, and resulting values."""

    line_total: int | None
    unit_price: int | None
    quantity: Decimal | None
    changes: dict[str, Any] = field(default_factory=dict)
    not_given: list[str] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ItemForm:
    """A product line's values and classification (FR-DSH-2, FR-DSH-4). The text as printed never changes (rule 5)."""

    line_total: str | None = None
    unit_price: str | None = None
    quantity: str | None = None
    category_id: str | None = None
    tag_ids: list[str] | None = None


@dataclass(frozen=True)
class ProductForm:
    """DL-149: a product bought, added from the products table: one expense with that single product line. The price
    is what was paid for the line, as text in the home currency; the quantity defaults to 1."""

    name: str
    price: str
    date: dt.date
    quantity: str | None = None
    merchant: str | None = None
    account_id: str | None = None
    category_id: str | None = None


class DashboardWrites:
    """The dashboard's forms as operation commands, run as `user_dashboard` (FR-DSH-2, FR-DSH-3, AC-11): the same
    commands, validation, matching, audit and undo as the chat; no mode approval for the owner. One form is one
    operation group (one undo), except a new movement with a category, which is classified right after it is
    registered (two groups) so the category is set as the owner's and teaches the hint (FR-CLS-4)."""

    def __init__(self, operations: OperationsService, units: IUnitOfWorkFactory, money: MoneyParser) -> None:
        self._operations = operations
        self._units = units
        self._money = money

    async def register(self, form: MovementForm) -> Result[OperationResult, ErrorDetail]:
        """DL-120: the same matching as the chat; the result's `details.matching` says what it found."""
        if form.type is None:
            return self._invalid("Choose the type.")
        minor = await self._minor(form.amount) if form.amount else Result.ok(None)
        if not minor.is_success:
            return minor.propagate()
        new = NewMovement(type=form.type, date=form.date, date_status=ValueStatus.CONFIRMED if form.date
                          else ValueStatus.PENDING, amount_minor=minor.value,
                          amount_status=ValueStatus.CONFIRMED if minor.value is not None else ValueStatus.PENDING,
                          original_amount_text=form.amount, account_id=form.account_id,
                          account_source=AccountSource.USER_STATED if form.account_id else AccountSource.DEFAULT,
                          counter_account_id=form.counter_account_id, merchant=form.merchant or None,
                          merchant_status=ValueStatus.CONFIRMED if form.merchant else None, note=form.note or None)
        done = await self._run(RegisterMovementsCommand(movements=[new]), None)
        if not done.is_success or not (form.category_id or form.tag_ids) or not done.value.created_ids:
            return done
        movement_id = done.value.created_ids[0]
        classified = await self._run(ClassifyCommand(classifications=[Classification(
            record_type="movement", record_id=movement_id, category_id=form.category_id, tag_ids=form.tag_ids)]),
            movement_id)
        return classified if not classified.is_success else done

    async def register_product(self, form: ProductForm) -> Result[OperationResult, ErrorDetail]:
        """DL-149: the same register command, matching, audit and undo as any new movement; a chosen category is
        set on the product line afterwards (its own group) as the owner's, so the hint learns it (FR-CLS-4)."""
        name = form.name.strip()
        if not name:
            return self._invalid("Write the product's name.")
        minor = await self._minor(form.price)
        if not minor.is_success:
            return minor.propagate()
        quantity = Decimal(1)
        if form.quantity and form.quantity.strip():
            parsed = NumberText().read(form.quantity)
            if parsed.value is None or parsed.value <= 0:
                return self._invalid("Write the quantity as digits, e.g. 2.")
            quantity = parsed.value
        item = NewItem(original_text=name, quantity=quantity, quantity_status=ValueStatus.CONFIRMED,
                       line_total_minor=minor.value, line_total_status=ValueStatus.CONFIRMED)
        new = NewMovement(type=MovementType.EXPENSE, date=form.date, date_status=ValueStatus.CONFIRMED,
                          amount_minor=minor.value, amount_status=ValueStatus.CONFIRMED, original_amount_text=form.price,
                          account_id=form.account_id,
                          account_source=AccountSource.USER_STATED if form.account_id else AccountSource.DEFAULT,
                          merchant=(form.merchant or "").strip() or None,
                          merchant_status=ValueStatus.CONFIRMED if (form.merchant or "").strip() else None,
                          items=[item])
        done = await self._run(RegisterMovementsCommand(movements=[new]), None)
        if not done.is_success or not form.category_id or not done.value.created_ids:
            return done
        async with self._units.read() as uow:
            items = await uow.items.find(Filter.where(movement_id=done.value.created_ids[0]))
        if not items.is_success or not items.value:
            return done
        classified = await self._run(ClassifyCommand(classifications=[Classification(
            record_type="item", record_id=items.value[0].id, category_id=form.category_id)]), items.value[0].id)
        return classified if not classified.is_success else done

    async def edit(self, movement_id: str, form: MovementForm) -> Result[OperationResult, ErrorDetail]:
        changes: dict[str, Any] = {}
        if form.amount is not None:
            minor = await self._minor(form.amount)
            if not minor.is_success:
                return minor.propagate()
            changes["amount_minor"] = minor.value
        if form.date is not None:
            changes["date"] = form.date.isoformat()
        for name in ("merchant", "note", "account_id"):
            if getattr(form, name) is not None:
                changes[name] = getattr(form, name)
        commands: list[Any] = []
        if form.type is not None:
            commands.append(SetTypeCommand(movement_id=movement_id, type=form.type,
                                           counter_account_id=form.counter_account_id))
        if changes:
            commands.append(EditFieldsCommand(record_type="movement", record_id=movement_id, changes=changes))
        if form.category_id is not None or form.tag_ids is not None:
            commands.append(ClassifyCommand(classifications=[Classification(
                record_type="movement", record_id=movement_id, category_id=form.category_id, tag_ids=form.tag_ids)]))
        return await self._one(commands, movement_id, "Edit in the dashboard")

    _ITEM_ERRORS = {"line_total_required": "A product line needs its price, e.g. 4.10.",
                    "invalid_amount": "Write the amount as digits with an optional decimal part, e.g. 12.50.",
                    "invalid_quantity": "Write the quantity as digits, e.g. 2 or 0,5."}

    async def edit_item(self, item_id: str, form: ItemForm) -> Result[OperationResult, ErrorDetail]:
        read = await self._item_values(item_id, form)
        if not read.is_success:
            return read.propagate()
        values = read.value
        if values.errors:
            first = self._ITEM_ERRORS[next(iter(values.errors.values()))]
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", first, {"fields": values.errors}))
        commands: list[Any] = []
        if values.changes:
            commands.append(EditFieldsCommand(record_type="item", record_id=item_id, changes=values.changes,
                                              not_given=values.not_given))
        if form.category_id is not None or form.tag_ids is not None:   # FR-DSH-4: the hint learns it
            commands.append(ClassifyCommand(classifications=[Classification(
                record_type="item", record_id=item_id, category_id=form.category_id, tag_ids=form.tag_ids)]))
        return await self._one(commands, item_id, "Edit a product in the dashboard")

    async def check_item(self, item_id: str, form: ItemForm) -> Result[dict[str, Any], ErrorDetail]:
        """DL-154: what a product-line edit would save, before saving: a message per field that cannot be read, and
        a warning when quantity × unit price would not match the line total. Field problems are codes
        (`line_total_required`, `invalid_amount`, `invalid_quantity`) for the browser to word. Reads only."""
        read = await self._item_values(item_id, form)
        if not read.is_success:
            return read.propagate()
        v = read.value
        return Result.ok({"fields": v.errors, "line_total_minor": v.line_total, "unit_price_minor": v.unit_price,
                          "quantity": None if v.quantity is None else str(v.quantity),
                          "expected_minor": None if v.errors else LineTotalCheck().mismatch(v.line_total, v.quantity,
                                                                                             v.unit_price)})

    async def _item_values(self, item_id: str, form: ItemForm) -> Result[_ItemValues, ErrorDetail]:
        """The edit's changes and the line's resulting values. Emptied fields mean "not known" (DL-154): the unit
        price and the quantity can be emptied (no quantity counts as 1, DL-85); the line total cannot."""
        async with self._units.read() as uow:
            found = await uow.items.get(item_id)
        if not found.is_success:
            return found.propagate()
        item = found.value
        if item is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "No such product line."))
        v = _ItemValues(line_total=item.line_total_minor, unit_price=item.unit_price_minor,
                        quantity=Decimal(item.quantity) if item.quantity is not None else None)
        for name, attribute, text in (("line_total", "line_total_minor", form.line_total),
                                      ("unit_price", "unit_price_minor", form.unit_price)):
            if text is None:
                continue
            if not text.strip():
                if name == "line_total":
                    v.errors[name] = "line_total_required"
                else:
                    v.changes[attribute] = None
                    v.not_given.append(attribute)
                    v.unit_price = None
                continue
            minor = await self._minor(text)
            if not minor.is_success:
                if minor.error_details.code != "invalid_amount":
                    return minor
                v.errors[name] = "invalid_amount"
                continue
            v.changes[attribute] = minor.value
            setattr(v, name if name == "unit_price" else "line_total", minor.value)
        if form.quantity is not None:
            if not form.quantity.strip():
                v.changes["quantity"] = None
                v.not_given.append("quantity")
                v.quantity = None
            else:
                parsed = NumberText().read(form.quantity)
                if parsed.value is None or parsed.value <= 0:
                    v.errors["quantity"] = "invalid_quantity"
                else:
                    v.changes["quantity"] = str(parsed.value)
                    v.quantity = Decimal(parsed.value)
        return Result.ok(v)

    async def delete(self, movement_id: str) -> Result[OperationResult, ErrorDetail]:
        return await self._run(SoftDeleteCommand(movement_ids=[movement_id]), movement_id)

    async def restore(self, movement_id: str) -> Result[OperationResult, ErrorDetail]:
        return await self._run(RestoreCommand(movement_ids=[movement_id]), movement_id)

    async def link(self, kind: LinkKind, from_id: str, to_id: str,
                   confirmed_over_limit: bool) -> Result[OperationResult, ErrorDetail]:
        return await self._run(LinkCommand(kind=kind, from_movement_id=from_id, to_movement_id=to_id,
                                           confirmed_over_limit=confirmed_over_limit), from_id)

    async def unlink(self, link_id: str) -> Result[OperationResult, ErrorDetail]:
        return await self._run(UnlinkCommand(link_id=link_id), link_id)

    async def create_account(self, name: str, kind: AccountKind,
                             identifier: str | None) -> Result[OperationResult, ErrorDetail]:
        return await self._run(CreateAccountCommand(account_name=name, kind=kind, identifier=identifier), None)

    async def update_account(self, command: UpdateAccountCommand) -> Result[OperationResult, ErrorDetail]:
        return await self._run(command, command.account_id)

    async def create_group(self, name: str, texts: list[str]) -> Result[OperationResult, ErrorDetail]:
        return await self._run(CreateEquivalenceGroupCommand(group_name=name, item_texts=texts), None)

    async def update_group(self, command: UpdateEquivalenceGroupCommand) -> Result[OperationResult, ErrorDetail]:
        return await self._run(command, command.equivalence_group_id)

    async def delete_group(self, group_id: str) -> Result[OperationResult, ErrorDetail]:
        return await self._run(DeleteEquivalenceGroupCommand(equivalence_group_id=group_id), group_id)

    async def revert(self, record_type: str, record_id: str, to_version: int,
                     preview: bool) -> Result[OperationResult, ErrorDetail]:
        """FR-EDT-4: back to an earlier version; `preview` writes nothing."""
        return await self._run(RevertRecordCommand(record_type=record_type, record_id=record_id,
                                                   to_version=to_version, preview=preview), record_id)

    async def _one(self, commands: list[Any], record_id: str, label: str) -> Result[OperationResult, ErrorDetail]:
        if not commands:
            return self._invalid("Nothing to change.")
        return await self._run(commands[0] if len(commands) == 1 else BulkCommand(label=label, commands=commands),
                               record_id)

    async def _run(self, command: Any, record_id: str | None) -> Result[OperationResult, ErrorDetail]:
        return await self._operations.execute(command, Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD, record_id))

    async def _minor(self, text: str) -> Result[int, ErrorDetail]:
        async with self._units.read() as uow:
            settings = await uow.settings.get()
        if not settings.is_success:
            return settings.propagate()
        currency = settings.value.home_currency if settings.value else None
        if currency is None:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("setup_required", "Set the home currency first."))
        return self._money.to_minor(text, currency)

    @staticmethod
    def _invalid(message: str) -> Result[Any, ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", message))
