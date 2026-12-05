"""Handlers for movement commands (operations.md §3). Each runs inside the caller's unit of work."""
from __future__ import annotations

import dataclasses
from typing import Any

from app.application.operations.commands.movements import (
    EditFieldsCommand,
    NewMovement,
    RegisterMovementsCommand,
    RestoreCommand,
    SetTypeCommand,
    SoftDeleteCommand,
)
from app.application.operations.handler_context import HandlerContext
from app.domain.models.document import Evidence
from app.domain.models.enums import (
    AccountSource,
    Actor,
    AuditAction,
    CurrencyChoice,
    DecidedBy,
    EvidenceKind,
    Lifecycle,
    Mode,
    MovementType,
    ReviewKind,
    ValueSource,
    ValueStatus,
)
from app.domain.models.filter import Filter
from app.domain.models.movement import Item, ItemTag, Link, Movement, MovementTag, ReceiptDiscount
from app.domain.rules.movement_validator import FollowUp, MovementDraft
from app.shared.result import ErrorDetail, ErrorType, Result

_OK: Result[None, ErrorDetail] = Result.ok(None)


class _Edits:
    """Status and source rules for values changed by an edit (FR-EDT-1, DL-21)."""

    @staticmethod
    def decided_by(hc: HandlerContext) -> DecidedBy | None:
        if hc.approved_proposal:
            return DecidedBy.AGENT   # the agent decided; the owner approved (DL-42)
        if hc.is_owner:
            return DecidedBy.USER
        return DecidedBy.AGENT if hc.actor is Actor.AGENT else None

    @staticmethod
    def category_source(hc: HandlerContext) -> ValueSource:
        # The owner's own choice is confirmed; an agent edit relays what the owner said (DL-21).
        return ValueSource.USER_CONFIRMED if hc.is_owner else ValueSource.USER_STATED


class _LinkCleanup:
    """FR-EDT-5: a change that breaks a link removes it, and the summary reports it."""

    @staticmethod
    async def unlink_all(hc: HandlerContext, movement_id: str, keep: Any = None) -> Result[None, ErrorDetail]:
        for side in ("from_movement_id", "to_movement_id"):
            found = await hc.uow.links.find(Filter.where(**{side: movement_id, "lifecycle": Lifecycle.ACTIVE}))
            if not found.is_success:
                return found
            for link in found.value:
                if keep is not None and keep(link, side):
                    continue
                done = await hc.writer.set_lifecycle("links", link, Lifecycle.DELETED, AuditAction.UNLINK)
                if not done.is_success:
                    return done
        return _OK


class _PendingFromDocument:
    """FR-EXT-4, DL-62: values a document printed but that could not be read are asked in one
    `pending_field` card per movement, with the text as printed (masked). Values not printed are not asked."""

    _MOVEMENT = {"total": "amount_status", "date": "date_status", "merchant": "merchant_status"}
    _ITEM = {"line_total": "line_total_status", "unit_price": "unit_price_status", "quantity": "quantity_status"}
    _KINDS = (EvidenceKind.DOCUMENT_TEXT, EvidenceKind.PHOTO)
    _MONEY = {"total", "line_total", "unit_price"}

    def follow_up(self, movement: Movement, items: list[Item], evidence: list[Evidence],
                  foreign: bool) -> FollowUp | None:
        by_id = {i.id: i for i in items}
        fields: list[dict[str, Any]] = []
        for row in evidence:
            if row.kind not in self._KINDS:
                continue
            if foreign and row.field in self._MONEY:
                continue   # a foreign amount is asked by its `foreign_currency` card (FR-EXT-7)
            item = by_id.get(row.item_id) if row.item_id else None
            status_field = (self._ITEM if item else self._MOVEMENT).get(row.field)
            record = item if item else movement
            if status_field and getattr(record, status_field) is ValueStatus.PENDING:
                fields.append({"field": row.field, "item_id": item.id if item else None,
                               "position": item.position if item else None, "printed": row.source_text})
        if not fields:
            return None
        return FollowUp(ReviewKind.PENDING_FIELD, "FR-EXT-4", {"movement_id": movement.id, "fields": fields})


class RegisterMovementsHandler:
    """Creates movements with items, discounts, tags and evidence (FR-MOV-1). Matching arrives in Epic 5."""

    _pending = _PendingFromDocument()

    async def handle(self, command: RegisterMovementsCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        for new in command.movements:
            done = await self._register(new, hc)
            if not done.is_success:
                return done
        return _OK

    async def _register(self, new: NewMovement, hc: HandlerContext) -> Result[None, ErrorDetail]:
        now = hc.clock.now()
        account_id, account_source = new.account_id, new.account_source
        if account_id is None:   # FR-EXT-6: default account, and the source says so (§4.4)
            account_id = hc.settings.default_account_id if hc.settings else None
            account_source = AccountSource.DEFAULT
        if account_id is None:
            return Result.fail(ErrorType.VALIDATION_ERROR,
                               ErrorDetail("VAL-5", "No account given and no default account set.", {"rule": "VAL-5"}))
        currency_choice = new.currency_choice
        if new.foreign_currency and currency_choice is None and hc.mode is Mode.AUTOMATIC \
                and hc.actor is Actor.AGENT and not hc.approved_proposal:
            currency_choice = CurrencyChoice.CONVERT   # FR-EXT-7: Automatic converts; the amount stays pending
        movement = Movement(
            id=hc.ids.new_id(), type=new.type, type_status=new.type_status, date=new.date,
            date_status=new.date_status, amount_minor=new.amount_minor, amount_status=new.amount_status,
            original_amount_text=hc.mask(new.original_amount_text), currency_choice=currency_choice,
            account_id=account_id, account_source=account_source, counter_account_id=new.counter_account_id,
            merchant=hc.mask(new.merchant), merchant_status=new.merchant_status, category_id=new.category_id,
            category_source=new.category_source, category_status=new.category_status,
            decided_by=_Edits.decided_by(hc), separate_override=new.separate_override, note=hc.mask(new.note),
            created_at=now, updated_at=now,
        )
        items = [
            Item(id=hc.ids.new_id(), movement_id=movement.id, position=position,
                 original_text=hc.mask(i.original_text) or "", quantity=i.quantity, quantity_status=i.quantity_status,
                 unit_price_minor=i.unit_price_minor, unit_price_status=i.unit_price_status,
                 line_total_minor=i.line_total_minor, line_total_status=i.line_total_status,
                 discount_minor=i.discount_minor, package_size_value=i.package_size_value,
                 package_size_unit=i.package_size_unit, category_id=i.category_id, category_source=i.category_source,
                 category_status=i.category_status, decided_by=movement.decided_by if i.category_id else None,
                 created_at=now, updated_at=now)
            for position, i in enumerate(new.items, start=1)
        ]
        discounts = [ReceiptDiscount(id=hc.ids.new_id(), movement_id=movement.id, amount_minor=d.amount_minor,
                                     original_text=hc.mask(d.original_text)) for d in new.receipt_discounts]
        item_tags = [ItemTag(id=hc.ids.new_id(), item_id=item.id, category_id=tag_id,
                             source=new.items[item.position - 1].category_source or ValueSource.USER_STATED,
                             created_at=now)
                     for item in items for tag_id in new.items[item.position - 1].tag_ids]
        movement_tags = [MovementTag(id=hc.ids.new_id(), movement_id=movement.id, category_id=tag_id,
                                     source=new.category_source or ValueSource.USER_STATED, created_at=now)
                         for tag_id in new.tag_ids]
        valid = await hc.validate_draft(MovementDraft(movement, items, discounts, item_tags, movement_tags))
        if not valid.is_success:
            return valid

        evidence: list[Evidence] = []
        for e in new.evidence:
            document = await hc.require("documents", e.document_id)
            if not document.is_success:
                return document
            if e.item_position is not None and not 1 <= e.item_position <= len(items):
                return Result.fail(ErrorType.VALIDATION_ERROR,
                                   ErrorDetail("invalid_input", "Evidence refers to an unknown item."))
            evidence.append(Evidence(
                id=hc.ids.new_id(), document_id=e.document_id, movement_id=movement.id,
                item_id=items[e.item_position - 1].id if e.item_position else None, kind=e.kind, page=e.page,
                field=e.field, source_text=hc.mask(e.source_text), created_at=now))
        asked = self._pending.follow_up(movement, items, evidence, foreign=bool(new.foreign_currency))
        if asked is not None:
            hc.follow_ups.append(asked)
        if new.foreign_currency and currency_choice is None:   # FR-EXT-7: the owner chooses
            hc.follow_ups.append(FollowUp(ReviewKind.FOREIGN_CURRENCY, "FR-EXT-7", {
                "movement_id": movement.id, "currency": new.foreign_currency,
                "printed": movement.original_amount_text, "as_is_minor": new.foreign_as_is_minor}))

        for repository, records in (("movements", [movement]), ("items", items), ("receipt_discounts", discounts),
                                    ("item_tags", item_tags), ("movement_tags", movement_tags),
                                    ("evidence", evidence)):
            for record in records:
                added = await hc.writer.add(repository, record)
                if not added.is_success:
                    return added
        return _OK


class EditFieldsHandler:
    """Changes values of a movement or an item (FR-EDT-1). Originals as read stay in the audit (rule 5)."""

    _EDITABLE: dict[str, frozenset[str]] = {
        "movement": frozenset({"date", "amount_minor", "merchant", "note", "account_id", "category_id",
                               "currency_choice"}),
        # `original_text` is the line as printed and is never overwritten (rule 5).
        "item": frozenset({"quantity", "unit_price_minor", "line_total_minor", "discount_minor",
                           "package_size_value", "package_size_unit", "category_id"}),
    }
    _TEXT = frozenset({"merchant", "note"})

    async def handle(self, command: EditFieldsCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        editable = self._EDITABLE.get(command.record_type)
        if editable is None or not command.changes or not set(command.changes) <= editable:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", "These fields cannot be edited.", {"fields": sorted(set(command.changes) - (editable or set()))}))
        repository = "movements" if command.record_type == "movement" else "items"
        current = await hc.require(repository, command.record_id)
        if not current.is_success:
            return current
        before = current.value
        row = hc.codec.to_dict(before)
        for name, value in command.changes.items():
            row[name] = hc.mask(value) if name in self._TEXT and isinstance(value, str) else value
            status_field = f"{name.removesuffix('_minor')}_status"   # amount_minor → amount_status
            if status_field in row:
                row[status_field] = (ValueStatus.PENDING if value is None else ValueStatus.USER_PROVIDED).value
            if name == "category_id":
                row["category_source"] = None if value is None else _Edits.category_source(hc).value
                row["category_status"] = None if value is None else ValueStatus.USER_PROVIDED.value
            if name == "account_id":
                row["account_source"] = AccountSource.USER_STATED.value
        after = hc.codec.from_dict(type(before), row)
        if not after.is_success:
            return after
        updated = await hc.writer.update(repository, before, after.value)
        if not updated.is_success:
            return updated
        movement_id = before.id if command.record_type == "movement" else before.movement_id
        movement = await hc.require("movements", movement_id)
        return movement if not movement.is_success else await hc.validate(movement.value)


class SetTypeHandler:
    """Changes a movement's type; a transfer needs a counter-account (VAL-6). Broken links are removed (FR-EDT-5)."""

    async def handle(self, command: SetTypeCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        current = await hc.require("movements", command.movement_id)
        if not current.is_success:
            return current
        before: Movement = current.value
        counter = command.counter_account_id if command.type is MovementType.TRANSFER else None
        after = dataclasses.replace(before, type=command.type, type_status=ValueStatus.USER_PROVIDED,
                                    counter_account_id=counter)
        updated = await hc.writer.update("movements", before, after)
        if not updated.is_success:
            return updated
        cleaned = await _LinkCleanup.unlink_all(hc, before.id, keep=lambda link, side: self._still_valid(link, side, command.type))
        return cleaned if not cleaned.is_success else await hc.validate(updated.value)

    @staticmethod
    def _still_valid(link: Link, side: str, new_type: MovementType) -> bool:
        if side == "to_movement_id":
            return new_type is MovementType.EXPENSE
        expected = MovementType.REFUND if link.kind.value == "refund_of" else MovementType.REIMBURSEMENT
        return new_type is expected


class SoftDeleteHandler:
    """Soft delete (FR-EDT-2): the movement leaves analyses but can be restored; its links are removed (FR-EDT-5)."""

    async def handle(self, command: SoftDeleteCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        for movement_id in command.movement_ids:
            current = await hc.require("movements", movement_id)
            if not current.is_success:
                return current
            if current.value.lifecycle is Lifecycle.DELETED:
                continue
            deleted = await hc.writer.set_lifecycle("movements", current.value, Lifecycle.DELETED, AuditAction.SOFT_DELETE)
            if not deleted.is_success:
                return deleted
            cleaned = await _LinkCleanup.unlink_all(hc, movement_id)
            if not cleaned.is_success:
                return cleaned
        return _OK


class RestoreHandler:
    """Restores soft-deleted movements. Links come back only by undoing the delete (DL-22)."""

    async def handle(self, command: RestoreCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        for movement_id in command.movement_ids:
            current = await hc.require("movements", movement_id)
            if not current.is_success:
                return current
            if current.value.lifecycle is Lifecycle.ACTIVE:
                continue
            restored = await hc.writer.set_lifecycle("movements", current.value, Lifecycle.ACTIVE, AuditAction.RESTORE)
            if not restored.is_success:
                return restored
            valid = await hc.validate(restored.value)   # VAL-5: its account must still be active
            if not valid.is_success:
                return valid
        return _OK
