"""Handlers for movement commands (operations.md §3). Each runs inside the caller's unit of work."""
from __future__ import annotations

import dataclasses
import datetime as dt
from dataclasses import dataclass
from typing import Any

from app.application.classification.classification_follow_ups import ClassificationFollowUps, Unclassified
from app.application.classification.hint_recorder import HintRecorder
from app.application.operations.commands.link_handlers import LinkHandler
from app.application.operations.commands.movements import (
    AttachEvidenceCommand,
    EditFieldsCommand,
    LinkCommand,
    NewItem,
    NewMovement,
    RegisterMovementsCommand,
    ReplaceItemsCommand,
    RestoreCommand,
    SetTypeCommand,
    SoftDeleteCommand,
)
from app.application.operations.handler_context import HandlerContext
from app.domain.models.document import Evidence
from app.domain.models.enums import (
    AccountSource,
    AuditAction,
    CurrencyChoice,
    DecidedBy,
    EvidenceKind,
    Lifecycle,
    LinkKind,
    Mode,
    MovementType,
    ReviewKind,
    ValueSource,
    ValueStatus,
)
from app.domain.models.filter import Filter
from app.domain.models.movement import Item, ItemTag, Link, Movement, MovementTag, ReceiptDiscount
from app.domain.rules.field_merger import FieldMerger
from app.domain.rules.hint_key import HintKey
from app.domain.rules.movement_validator import FollowUp, MovementDraft
from app.domain.rules.pending_fields import PendingFields
from app.shared.result import ErrorDetail, ErrorType, Result
from app.shared.text_normalizer import TextNormalizer

_OK: Result[None, ErrorDetail] = Result.ok(None)


class _Edits:
    """Status and source rules for values changed by an edit (FR-EDT-1, DL-21)."""

    @staticmethod
    def decided_by(hc: HandlerContext) -> DecidedBy | None:
        if hc.approved_proposal:
            return DecidedBy.AGENT   # the agent decided; the owner approved (DL-42)
        if hc.is_owner:
            return DecidedBy.USER
        return DecidedBy.AGENT if hc.actor.acts_for_agent else None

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
                return found.propagate()
            for link in found.value:
                if keep is not None and keep(link, side):
                    continue
                done = await hc.writer.set_lifecycle("links", link, Lifecycle.DELETED, AuditAction.UNLINK)
                if not done.is_success:
                    return done.propagate()
        return _OK


class _PendingFromDocument:
    """FR-EXT-4, DL-62: values a document printed but that could not be read are asked in one
    `pending_field` card per movement, with the text as printed (masked). Values not printed are not asked."""

    _FIELDS = PendingFields()
    _KINDS = (EvidenceKind.DOCUMENT_TEXT, EvidenceKind.PHOTO)
    _MONEY = {"total", "line_total", "unit_price"}

    def follow_up(self, movement: Movement, items: list[Item], evidence: list[Evidence],
                  foreign: bool, sent_on: dt.date | None = None) -> FollowUp | None:
        by_id = {i.id: i for i in items}
        fields: list[dict[str, Any]] = []
        for row in evidence:
            if row.kind not in self._KINDS:
                continue
            if foreign and row.field in self._MONEY:
                continue   # a foreign amount is asked by its `foreign_currency` card (FR-EXT-7)
            item = by_id.get(row.item_id) if row.item_id else None
            status_field = self._FIELDS.status_field(row.field, item is not None)
            record = item if item else movement
            if status_field and getattr(record, status_field) is ValueStatus.PENDING:
                entry = {"field": row.field, "item_id": item.id if item else None,
                         "position": item.position if item else None, "printed": row.source_text}
                if row.field == "date" and row.source_text is None and sent_on is not None:
                    entry["sent_on"] = sent_on.isoformat()   # DL-161: an undated photo; its day is offered
                fields.append(entry)
        if not fields:
            return None
        return FollowUp(ReviewKind.PENDING_FIELD, "FR-EXT-4", {"movement_id": movement.id, "fields": fields})

    @staticmethod
    async def sent_on(evidence: list[Evidence], hc: HandlerContext) -> Result[dt.date | None, ErrorDetail]:
        """DL-161: the day an undated photo was sent, in the owner's time zone."""
        row = next((e for e in evidence if e.field == "date" and e.kind is EvidenceKind.PHOTO
                    and e.source_text is None), None)
        if row is None:
            return Result.ok(None)
        document = await hc.require("documents", row.document_id)
        if not document.is_success:
            return document.propagate()
        return Result.ok(hc.local_date(document.value.received_at))


class _LinksOnRegister:
    """FR-MOV-2/3, VAL-2: a new refund or reimbursement and the expense(s) it may belong to.

    One candidate → linked now (the original stays unchanged). Over the VAL-2 limit without the owner's
    confirmation → registered unlinked, and a card asks to link anyway (DL-8). Several candidates never get
    here: the operations layer turns them into a "which one?" card first (DL-67)."""

    _KINDS = {MovementType.REFUND: LinkKind.REFUND_OF, MovementType.REIMBURSEMENT: LinkKind.REIMBURSEMENT_OF}

    def __init__(self, links: LinkHandler) -> None:
        self._links = links

    async def link(self, movement: Movement, candidates: list[str], hc: HandlerContext) -> Result[None, ErrorDetail]:
        kind = self._KINDS.get(movement.type)
        if kind is None:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "FR-MOV-2", "Only a refund or a reimbursement links to an expense.", {"rule": "FR-MOV-2"}))
        candidates = list(dict.fromkeys(candidates))
        if len(candidates) > 1:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "FR-MOV-3", "Several expenses: the owner chooses one on a card.", {"rule": "FR-MOV-3"}))
        linked = await self._links.handle(LinkCommand(kind=kind, from_movement_id=movement.id,
                                                      to_movement_id=candidates[0]), hc)
        if linked.is_success or linked.error_details is None or linked.error_details.details.get("rule") != "VAL-2":
            return linked
        # VAL-2: more than the expense. Kept unlinked; the owner confirms the link on a card (DL-8).
        hc.follow_ups.append(FollowUp(ReviewKind.PROPOSED_CHANGE, "VAL-2", {
            "movement_id": movement.id, "reason": "VAL-2",
            "command": self._command(kind, movement.id, candidates[0], True)}))
        return _OK

    @staticmethod
    def _command(kind: LinkKind, source: str, expense: str, confirmed: bool) -> dict[str, Any]:
        return {"command": "link", "kind": kind.value, "from_movement_id": source, "to_movement_id": expense,
                "confirmed_over_limit": confirmed}


class RegisterMovementsHandler:
    """Creates movements with items, discounts, tags and evidence (FR-MOV-1). Matching runs before, in the
    operations layer (operations.md §4); a refund or reimbursement may be linked here (FR-MOV-2)."""

    _pending = _PendingFromDocument()

    def __init__(self, links: LinkHandler, classification: ClassificationFollowUps) -> None:
        self._links = _LinksOnRegister(links)
        self._classification = classification

    async def handle(self, command: RegisterMovementsCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        for new in command.movements:
            done = await self._register(new, hc)
            if not done.is_success:
                return done.propagate()
        return _OK

    async def _register(self, new: NewMovement, hc: HandlerContext) -> Result[None, ErrorDetail]:
        built = _MovementParts.build(new, hc)
        if not built.is_success:
            return built.propagate()
        parts = built.value
        valid = await hc.validate_draft(MovementDraft(parts.movement, parts.items, parts.discounts,
                                                      parts.item_tags, parts.movement_tags))
        if not valid.is_success:
            return valid.propagate()
        evidence = await _MovementParts.evidence(new, parts.movement.id, parts.items, hc)
        if not evidence.is_success:
            return evidence.propagate()
        sent_on = await self._pending.sent_on(evidence.value, hc)
        if not sent_on.is_success:
            return sent_on.propagate()
        asked = self._pending.follow_up(parts.movement, parts.items, evidence.value, foreign=bool(new.foreign_currency),
                                        sent_on=sent_on.value)
        if asked is not None:
            hc.follow_ups.append(asked)
        if new.foreign_currency and parts.movement.currency_choice is None:   # FR-EXT-7: the owner chooses
            hc.follow_ups.append(FollowUp(ReviewKind.FOREIGN_CURRENCY, "FR-EXT-7", {
                "movement_id": parts.movement.id, "currency": new.foreign_currency,
                "printed": parts.movement.original_amount_text, "as_is_minor": new.foreign_as_is_minor}))
        written = await _MovementParts.write(hc, [parts.movement], parts.items, parts.discounts, parts.item_tags,
                                             parts.movement_tags, evidence.value)
        if not written.is_success:
            return written.propagate()
        cards = await self._classification.open(parts.movement, _Suggestions.of(new, parts.movement, parts.items), hc)
        if not cards.is_success or not new.links_to:
            return cards
        return await self._links.link(parts.movement, new.links_to, hc)


class _Suggestions:
    """What still needs a category after a write, with the agent's suggestion (DL-75, DL-76)."""

    @staticmethod
    def of(new: NewMovement, movement: Movement, items: list[Item]) -> list[Unclassified]:
        if not items:
            return [Unclassified(movement, new.suggested_category_id)]
        return [Unclassified(item, new.items[item.position - 1].suggested_category_id) for item in items]


@dataclass(frozen=True)
class _Parts:
    movement: Movement
    items: list[Item]
    discounts: list[ReceiptDiscount]
    item_tags: list[ItemTag]
    movement_tags: list[MovementTag]


class _MovementParts:
    """A `NewMovement` → the records it becomes (masked, INV-10). Shared by register and attach."""

    @staticmethod
    def build(new: NewMovement, hc: HandlerContext, movement_id: str | None = None) -> Result[_Parts, ErrorDetail]:
        now = hc.clock.now()
        account_id, account_source = new.account_id, new.account_source
        if account_id is None:   # FR-EXT-6: default account, and the source says so (§4.4)
            account_id = hc.settings.default_account_id if hc.settings else None
            account_source = AccountSource.DEFAULT
        if account_id is None:
            return Result.fail(ErrorType.VALIDATION_ERROR,
                               ErrorDetail("validation_failed", "No account given and no default account set.", {"rule": "VAL-5"}))
        currency_choice = new.currency_choice
        if new.foreign_currency and currency_choice is None and hc.mode is Mode.AUTOMATIC \
                and hc.actor.acts_for_agent and not hc.approved_proposal:
            currency_choice = CurrencyChoice.CONVERT   # FR-EXT-7: Automatic converts; the amount stays pending
        movement = Movement(
            id=movement_id or hc.ids.new_id(), type=new.type, type_status=new.type_status, date=new.date,
            date_status=new.date_status, amount_minor=new.amount_minor, amount_status=new.amount_status,
            original_amount_text=hc.mask(new.original_amount_text), currency_choice=currency_choice,
            account_id=account_id, account_source=account_source, counter_account_id=new.counter_account_id,
            merchant=hc.mask(new.merchant), merchant_status=new.merchant_status, category_id=new.category_id,
            category_source=new.category_source, category_status=new.category_status,
            decided_by=_Edits.decided_by(hc), separate_override=new.separate_override,
            separate_from_json=list(new.separate_from), note=hc.mask(new.note), created_at=now, updated_at=now,
        )
        items, item_tags = _MovementParts.items(new.items, movement.id, movement.decided_by, hc)
        discounts = [ReceiptDiscount(id=hc.ids.new_id(), movement_id=movement.id, amount_minor=d.amount_minor,
                                     original_text=hc.mask(d.original_text)) for d in new.receipt_discounts]
        movement_tags = [MovementTag(id=hc.ids.new_id(), movement_id=movement.id, category_id=tag_id,
                                     source=new.category_source or ValueSource.USER_STATED, created_at=now)
                         for tag_id in new.tag_ids]
        return Result.ok(_Parts(movement, items, discounts, item_tags, movement_tags))

    @staticmethod
    def items(new: list[NewItem], movement_id: str, decided_by: DecidedBy | None,
              hc: HandlerContext) -> tuple[list[Item], list[ItemTag]]:
        """Product lines and their tags, positions from 1 (masked, INV-10)."""
        now = hc.clock.now()
        items = [
            Item(id=hc.ids.new_id(), movement_id=movement_id, position=position,
                 original_text=hc.mask(i.original_text) or "", quantity=i.quantity, quantity_status=i.quantity_status,
                 unit_price_minor=i.unit_price_minor, unit_price_status=i.unit_price_status,
                 line_total_minor=i.line_total_minor, line_total_status=i.line_total_status,
                 discount_minor=i.discount_minor, package_size_value=i.package_size_value,
                 package_size_unit=i.package_size_unit, category_id=i.category_id, category_source=i.category_source,
                 category_status=i.category_status, decided_by=decided_by if i.category_id else None,
                 created_at=now, updated_at=now)
            for position, i in enumerate(new, start=1)
        ]
        item_tags = [ItemTag(id=hc.ids.new_id(), item_id=item.id, category_id=tag_id,
                             source=new[item.position - 1].category_source or ValueSource.USER_STATED,
                             created_at=now)
                     for item in items for tag_id in new[item.position - 1].tag_ids]
        return items, item_tags

    @staticmethod
    async def evidence(new: NewMovement, movement_id: str, items: list[Item],
                       hc: HandlerContext) -> Result[list[Evidence], ErrorDetail]:
        """Evidence rows; one that points at an item not written (attach without items) keeps only its field."""
        now = hc.clock.now()
        rows: list[Evidence] = []
        for e in new.evidence:
            document = await hc.require("documents", e.document_id)
            if not document.is_success:
                return document.propagate()
            if e.item_position is not None and not 1 <= e.item_position <= len(new.items):
                return Result.fail(ErrorType.VALIDATION_ERROR,
                                   ErrorDetail("invalid_input", "Evidence refers to an unknown item."))
            item_id = items[e.item_position - 1].id if e.item_position and e.item_position <= len(items) else None
            rows.append(Evidence(
                id=hc.ids.new_id(), document_id=e.document_id, movement_id=movement_id, item_id=item_id,
                kind=e.kind, page=e.page, field=e.field, source_text=hc.mask(e.source_text), created_at=now))
        return Result.ok(rows)

    @staticmethod
    async def write(hc: HandlerContext, *groups: list[Any]) -> Result[None, ErrorDetail]:
        names = ("movements", "items", "receipt_discounts", "item_tags", "movement_tags", "evidence")
        for repository, records in zip(names, groups):
            for record in records:
                added = await hc.writer.add(repository, record)
                if not added.is_success:
                    return added.propagate()
        return _OK


class AttachEvidenceHandler:
    """FR-DUP-3, INV-4: an exact match adds evidence to the existing movement instead of a second one.
    Newly known values fill only what it lacks (DL-69). A value or product list that differs is never applied:
    it opens a card that keeps it until the owner chooses (DL-159, rule 15)."""

    _pending = _PendingFromDocument()

    def __init__(self, merger: FieldMerger, classification: ClassificationFollowUps) -> None:
        self._merger = merger
        self._classification = classification

    async def handle(self, command: AttachEvidenceCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        current = await hc.require("movements", command.movement_id)
        if not current.is_success:
            return current.propagate()
        before = current.value
        if before.lifecycle is not Lifecycle.ACTIVE:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("not_active", "The movement is not active.",
                                                               {"id": before.id}))
        stored_items = await hc.uow.items.find(Filter.where(movement_id=before.id))
        if not stored_items.is_success:
            return stored_items.propagate()
        active_items = [i for i in stored_items.value if i.lifecycle is Lifecycle.ACTIVE]
        built = _MovementParts.build(command.incoming, hc, movement_id=before.id)
        if not built.is_success:
            return built.propagate()
        incoming = built.value
        plan = self._merger.merge(before, len(active_items), incoming.movement, len(incoming.items))
        after = before
        changes = dict(plan.changes)
        cleared = plan.add_items and bool(incoming.items) and before.category_id is not None
        if cleared:   # FR-CLS-3: products now carry the categories; the old value stays in the audit
            changes.update(category_id=None, category_source=None, category_status=None)
        if hc.actor.acts_for_agent and not hc.approved_proposal and before.decided_by is not DecidedBy.AGENT:
            changes.update(decided_by=DecidedBy.AGENT)   # FR-DUP-4: "same purchase" was settled by the agent
        if changes:
            row = hc.codec.to_dict(before)
            row.update(changes)
            converted = hc.codec.from_dict(type(before), row)
            if not converted.is_success:
                return converted.propagate()
            after = converted.value
            updated = await hc.writer.update("movements", before, after)
            if not updated.is_success:
                return updated.propagate()
        new_items = incoming.items if plan.add_items else []
        new_tags = incoming.item_tags if plan.add_items else []
        discounts = incoming.discounts if plan.add_items else []
        evidence = await _MovementParts.evidence(command.incoming, before.id, new_items, hc)
        if not evidence.is_success:
            return evidence.propagate()
        written = await _MovementParts.write(hc, [], new_items, discounts, new_tags, [], evidence.value)
        if not written.is_success:
            return written.propagate()
        if new_items:   # the products that arrived need their categories (FR-CLS-3, DL-76)
            cards = await self._classification.open(after, _Suggestions.of(command.incoming, after, new_items), hc)
            if not cards.is_success:
                return cards.propagate()
        valid = await hc.validate(after)          # VAL-4 when items arrived, VAL-3 for a filled date
        if not valid.is_success:
            return valid.propagate()
        sent_on = await self._pending.sent_on(evidence.value, hc)
        if not sent_on.is_success:
            return sent_on.propagate()
        asked = self._pending.follow_up(after, active_items + new_items, evidence.value,
                                        foreign=bool(command.incoming.foreign_currency), sent_on=sent_on.value)
        if asked is not None:
            hc.follow_ups.append(asked)
        hc.follow_ups.extend(self._differences(after, plan.differences, incoming.movement, active_items,
                                               command.incoming.items, hc))
        hc.report.setdefault("attached", []).append({
            "movement_id": before.id, "filled": [k for k in plan.changes if not k.endswith(("_status", "_source"))],
            "items_added": len(new_items), "differences": plan.differences,
            **({"category_cleared": True} if cleared else {})})
        return _OK

    def _differences(self, stored: Movement, fields: list[str], read: Movement, stored_items: list[Item],
                     read_items: list[NewItem], hc: HandlerContext) -> list[FollowUp]:
        """DL-159: one card for the values that differ, one for products that differ; each keeps what was read."""
        cards: list[FollowUp] = []
        if fields:
            cards.append(FollowUp(ReviewKind.VALUE_DIFFERENCE, "DL-159", {"movement_id": stored.id, "fields": [
                {"field": name, "stored": self._plain(getattr(stored, name)), "new": self._plain(getattr(read, name))}
                for name in fields]}))
        if stored_items and read_items and self._lines(stored_items) != self._lines(read_items):
            replacement = ReplaceItemsCommand(movement_id=stored.id, items=read_items)
            cards.append(FollowUp(ReviewKind.PRODUCT_DIFFERENCE, "DL-159", {
                "movement_id": stored.id,
                "stored": [i.original_text for i in sorted(stored_items, key=lambda i: i.position)],
                "new": [hc.mask(i.original_text) or "" for i in read_items],
                "replacement": {"command": replacement.name, **hc.codec.to_dict(replacement)}}))
        return cards

    @staticmethod
    def _plain(value: Any) -> Any:
        """A value as JSON: dates as ISO text."""
        return value.isoformat() if hasattr(value, "isoformat") else value

    @staticmethod
    def _lines(items: list[Item] | list[NewItem]) -> list[tuple[str, int | None]]:
        ordered = sorted(items, key=lambda i: i.position) if items and isinstance(items[0], Item) else items
        return [(" ".join(i.original_text.casefold().split()), i.line_total_minor) for i in ordered]


class ReplaceItemsHandler:
    """`replace_items` (DL-159): the owner chose another document's products. The stored ones are soft-deleted,
    so undo brings them back (FR-EDT-3); the new ones get their classification cards (FR-CLS-3)."""

    def __init__(self, classification: ClassificationFollowUps) -> None:
        self._classification = classification

    async def handle(self, command: ReplaceItemsCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        current = await hc.require("movements", command.movement_id)
        if not current.is_success:
            return current.propagate()
        movement = current.value
        if movement.lifecycle is not Lifecycle.ACTIVE:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("not_active", "The movement is not active.",
                                                               {"id": movement.id}))
        stored = await hc.uow.items.find(Filter.where(movement_id=movement.id, lifecycle=Lifecycle.ACTIVE))
        if not stored.is_success:
            return stored.propagate()
        for item in stored.value:
            removed = await hc.writer.set_lifecycle("items", item, Lifecycle.DELETED, AuditAction.SOFT_DELETE)
            if not removed.is_success:
                return removed.propagate()
        items, item_tags = _MovementParts.items(command.items, movement.id, _Edits.decided_by(hc), hc)
        written = await _MovementParts.write(hc, [], items, [], item_tags)
        if not written.is_success:
            return written.propagate()
        cards = await self._classification.open(movement, [
            Unclassified(item, command.items[item.position - 1].suggested_category_id) for item in items], hc)
        if not cards.is_success:
            return cards.propagate()
        valid = await hc.validate(movement)   # VAL-4: the new lines against the total
        return valid.propagate() if not valid.is_success else _OK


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

    def __init__(self, normalizer: TextNormalizer, hints: HintRecorder) -> None:
        self._normalizer = normalizer
        self._hints = hints

    async def handle(self, command: EditFieldsCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        editable = self._EDITABLE.get(command.record_type)
        if editable is None or not command.changes or not set(command.changes) <= editable:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", "These fields cannot be edited.", {"fields": sorted(set(command.changes) - (editable or set()))}))
        repository = "movements" if command.record_type == "movement" else "items"
        current = await hc.require(repository, command.record_id)
        if not current.is_success:
            return current.propagate()
        before = current.value
        row = hc.codec.to_dict(before)
        for name, value in command.changes.items():
            row[name] = hc.mask(value) if name in self._TEXT and isinstance(value, str) else value
            status_field = f"{name.removesuffix('_minor')}_status"   # amount_minor → amount_status
            if status_field in row:
                if value is None and name in command.not_given:   # DL-154: emptied by the owner: not known
                    row[status_field] = None
                else:
                    row[status_field] = (ValueStatus.PENDING if value is None else ValueStatus.USER_PROVIDED).value
            if name == "category_id":
                row["category_source"] = None if value is None else _Edits.category_source(hc).value
                row["category_status"] = None if value is None else ValueStatus.USER_PROVIDED.value
            if name == "account_id":
                row["account_source"] = AccountSource.USER_STATED.value
        after = hc.codec.from_dict(type(before), row)
        if not after.is_success:
            return after.propagate()
        updated = await hc.writer.update(repository, before, after.value)
        if not updated.is_success:
            return updated.propagate()
        category_id = command.changes.get("category_id")
        if category_id is not None:   # a category the owner gave is a classification: the hint learns it (§5)
            key = (HintKey.of_item(before.original_text, self._normalizer) if command.record_type == "item"
                   else HintKey.of_merchant(after.value.merchant, self._normalizer))
            if key is not None:
                recorded = await self._hints.record(hc, key, str(category_id), before.id)
                if not recorded.is_success:
                    return recorded.propagate()
        movement_id = before.id if command.record_type == "movement" else before.movement_id
        movement = await hc.require("movements", movement_id)
        return movement if not movement.is_success else await hc.validate(movement.value)


class SetTypeHandler:
    """Changes a movement's type; a transfer needs a counter-account (VAL-6). Broken links are removed (FR-EDT-5)."""

    async def handle(self, command: SetTypeCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        current = await hc.require("movements", command.movement_id)
        if not current.is_success:
            return current.propagate()
        before: Movement = current.value
        counter = command.counter_account_id if command.type is MovementType.TRANSFER else None
        after = dataclasses.replace(before, type=command.type, type_status=ValueStatus.USER_PROVIDED,
                                    counter_account_id=counter)
        updated = await hc.writer.update("movements", before, after)
        if not updated.is_success:
            return updated.propagate()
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
                return current.propagate()
            if current.value.lifecycle is Lifecycle.DELETED:
                continue
            deleted = await hc.writer.set_lifecycle("movements", current.value, Lifecycle.DELETED, AuditAction.SOFT_DELETE)
            if not deleted.is_success:
                return deleted.propagate()
            cleaned = await _LinkCleanup.unlink_all(hc, movement_id)
            if not cleaned.is_success:
                return cleaned.propagate()
        return _OK


class RestoreHandler:
    """Restores soft-deleted movements. Links come back only by undoing the delete (DL-22)."""

    async def handle(self, command: RestoreCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        for movement_id in command.movement_ids:
            current = await hc.require("movements", movement_id)
            if not current.is_success:
                return current.propagate()
            if current.value.lifecycle is Lifecycle.ACTIVE:
                continue
            restored = await hc.writer.set_lifecycle("movements", current.value, Lifecycle.ACTIVE, AuditAction.RESTORE)
            if not restored.is_success:
                return restored.propagate()
            valid = await hc.validate(restored.value)   # VAL-5: its account must still be active
            if not valid.is_success:
                return valid.propagate()
        return _OK
