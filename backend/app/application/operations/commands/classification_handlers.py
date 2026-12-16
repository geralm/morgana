"""Handlers for classification and hints (operations.md §3, §5)."""
from __future__ import annotations

import dataclasses
from typing import Any

from app.application.classification.hint_recorder import HintRecorder
from app.application.operations.commands.classification import (
    Classification,
    ClassifyCommand,
    CreateEquivalenceGroupCommand,
    DeleteEquivalenceGroupCommand,
    DeleteHintCommand,
    StoreHintEmbeddingsCommand,
    UpdateEquivalenceGroupCommand,
    UpdateHintCommand,
)
from app.application.operations.handler_context import HandlerContext
from app.domain.models.category import Category
from app.domain.models.classification import EquivalenceGroup, EquivalenceMember
from app.domain.models.enums import (
    AuditAction,
    CategoryKind,
    DecidedBy,
    Lifecycle,
    ValueSource,
    ValueStatus,
)
from app.domain.models.filter import Filter
from app.domain.models.movement import Item, ItemTag, Movement, MovementTag
from app.domain.rules.hint_key import HintKey
from app.shared.result import ErrorDetail, ErrorType, Result
from app.shared.text_normalizer import TextNormalizer

_OK: Result[None, ErrorDetail] = Result.ok(None)


class _Catalog:
    """INV-7 / VAL-5: only active entries of the right kind are assigned."""

    @staticmethod
    def check(category_id: str, kind: CategoryKind, categories: dict[str, Category],
              field: str) -> Result[None, ErrorDetail]:
        category = categories.get(category_id)
        if category is None or category.lifecycle is not Lifecycle.ACTIVE or category.kind is not kind:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "validation_failed", "The category does not exist or is not active.",
                {"rule": "VAL-5", "field": field, "category_id": category_id}))
        return _OK


class ClassifyHandler:
    """`classify` (operations.md §3). Who decided sets source and status:
    - the owner, or the owner approving the agent's proposal: `user_confirmed` (or `user_stated` when the owner
      gave it), status `user_provided`, and the hint is upserted (FR-CLS-4, FR-CLS-8);
    - the agent on its own (Automatic, Epic 9): `hint` or `agent_judgment`, status `confirmed`, no hint;
      relaying the owner's words: `user_stated`, `user_provided`, hint upserted (DL-21).
    A movement with products is classified through its products (FR-CLS-3)."""

    _AGENT_SOURCES = (ValueSource.HINT, ValueSource.AGENT_JUDGMENT, ValueSource.USER_STATED)

    def __init__(self, normalizer: TextNormalizer, hints: HintRecorder) -> None:
        self._normalizer = normalizer
        self._hints = hints

    async def handle(self, command: ClassifyCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        if not command.classifications:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", "Nothing to classify."))
        categories = await hc.categories()
        if not categories.is_success:
            return categories.propagate()
        for entry in command.classifications:
            done = await self._one(entry, categories.value, hc)
            if not done.is_success:
                return done.propagate()
        return _OK

    def _source(self, entry: Classification, hc: HandlerContext) -> tuple[ValueSource, ValueStatus]:
        if hc.approved_proposal:
            return ValueSource.USER_CONFIRMED, ValueStatus.USER_PROVIDED
        if hc.is_owner:
            source = entry.source if entry.source is ValueSource.USER_STATED else ValueSource.USER_CONFIRMED
            return source, ValueStatus.USER_PROVIDED
        source = entry.source if entry.source in self._AGENT_SOURCES else ValueSource.AGENT_JUDGMENT
        return source, ValueStatus.USER_PROVIDED if source is ValueSource.USER_STATED else ValueStatus.CONFIRMED

    async def _one(self, entry: Classification, categories: dict[str, Category],
                   hc: HandlerContext) -> Result[None, ErrorDetail]:
        if entry.category_id is None and entry.tag_ids is None:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", "Nothing to classify."))
        repository = "items" if entry.record_type == "item" else "movements"
        current = await hc.require(repository, entry.record_id)
        if not current.is_success:
            return current.propagate()
        record: Item | Movement = current.value
        if record.lifecycle is not Lifecycle.ACTIVE:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "The record was deleted.",
                                                                {"id": record.id}))
        if isinstance(record, Movement):
            items = await hc.uow.items.find(Filter.where(movement_id=record.id, lifecycle=Lifecycle.ACTIVE))
            if not items.is_success:
                return items.propagate()
            if items.value and entry.category_id is not None:
                return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                    "classify_items", "This movement has products: classify the products instead.",
                    {"rule": "FR-CLS-3", "movement_id": record.id}))
        if entry.category_id is not None:
            checked = _Catalog.check(entry.category_id, CategoryKind.CATEGORY, categories, "category_id")
            if not checked.is_success:
                return checked.propagate()
        for tag_id in entry.tag_ids or []:
            checked = _Catalog.check(tag_id, CategoryKind.TAG, categories, "tag_ids")
            if not checked.is_success:
                return checked.propagate()
        source, status = self._source(entry, hc)
        if entry.category_id is not None:
            changes: dict[str, Any] = {"category_id": entry.category_id, "category_source": source,
                                       "category_status": status}
            if isinstance(record, Item):
                changes["decided_by"] = self._decided_by(hc)
            after = dataclasses.replace(record, **changes)
            if after != record:
                updated = await hc.writer.update(repository, record, after)
                if not updated.is_success:
                    return updated.propagate()
        if entry.tag_ids is not None:
            tagged = await self._tags(record, list(dict.fromkeys(entry.tag_ids)), source, hc)
            if not tagged.is_success:
                return tagged.propagate()
        if entry.category_id is not None and status is ValueStatus.USER_PROVIDED:
            key = (HintKey.of_item(record.original_text, self._normalizer) if isinstance(record, Item)
                   else HintKey.of_merchant(record.merchant, self._normalizer))   # DL-77
            if key is not None:
                recorded = await self._hints.record(hc, key, entry.category_id, record.id)
                if not recorded.is_success:
                    return recorded.propagate()
        return _OK

    @staticmethod
    def _decided_by(hc: HandlerContext) -> DecidedBy:
        if hc.approved_proposal or not hc.is_owner:
            return DecidedBy.AGENT
        return DecidedBy.USER

    @staticmethod
    async def _tags(record: Item | Movement, wanted: list[str], source: ValueSource,
                    hc: HandlerContext) -> Result[None, ErrorDetail]:
        """Replaces the record's tag set; removed tag rows stay in the audit, so undo adds them back (DL-71)."""
        is_item = isinstance(record, Item)
        repository = "item_tags" if is_item else "movement_tags"
        owner_field = "item_id" if is_item else "movement_id"
        found = await getattr(hc.uow, repository).find(Filter.where(**{owner_field: record.id}))
        if not found.is_success:
            return found.propagate()
        have = {t.category_id: t for t in found.value}
        for category_id, row in have.items():
            if category_id not in wanted:
                removed = await hc.writer.remove(repository, row)
                if not removed.is_success:
                    return removed.propagate()
        now = hc.clock.now()
        for category_id in wanted:
            if category_id in have:
                continue
            row = (ItemTag(id=hc.ids.new_id(), item_id=record.id, category_id=category_id, source=source, created_at=now)
                   if is_item else
                   MovementTag(id=hc.ids.new_id(), movement_id=record.id, category_id=category_id, source=source,
                               created_at=now))
            added = await hc.writer.add(repository, row)
            if not added.is_success:
                return added.propagate()
        return _OK


class UpdateHintHandler:
    """`update_hint` (FR-CLS-6): a hint's new category, or a merchant hint confirmed on a card (FR-CLS-4).
    Only the hint changes (INV-6)."""

    def __init__(self, normalizer: TextNormalizer, hints: HintRecorder) -> None:
        self._normalizer = normalizer
        self._hints = hints

    async def handle(self, command: UpdateHintCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        if (command.hint_id is None) == (command.merchant is None):
            return Result.fail(ErrorType.VALIDATION_ERROR,
                               ErrorDetail("invalid_input", "Give either a hint or a merchant."))
        categories = await hc.categories()
        if not categories.is_success:
            return categories.propagate()
        checked = _Catalog.check(command.category_id, CategoryKind.CATEGORY, categories.value, "category_id")
        if not checked.is_success:
            return checked.propagate()
        if command.merchant is not None:
            key = HintKey.of_merchant(command.merchant, self._normalizer)
            if key is None:
                return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", "A merchant needs a name."))
            recorded = await self._hints.record(hc, key, command.category_id, None)
            return recorded if not recorded.is_success else _OK
        current = await hc.require("hints", command.hint_id)
        if not current.is_success:
            return current.propagate()
        hint = current.value
        if hint.lifecycle is not Lifecycle.ACTIVE:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "The hint was deleted.", {"id": hint.id}))
        if hint.category_id == command.category_id:
            return _OK
        saved = await hc.writer.update("hints", hint, dataclasses.replace(hint, category_id=command.category_id,
                                                                          confirmations=1))
        return saved if not saved.is_success else _OK


class DeleteHintHandler:
    """`delete_hint` (FR-CLS-6): soft delete, undoable; future lookups no longer see it (INV-6)."""

    async def handle(self, command: DeleteHintCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        current = await hc.require("hints", command.hint_id)
        if not current.is_success:
            return current.propagate()
        if current.value.lifecycle is Lifecycle.DELETED:
            return _OK
        deleted = await hc.writer.set_lifecycle("hints", current.value, Lifecycle.DELETED, AuditAction.SOFT_DELETE)
        return deleted if not deleted.is_success else _OK


class StoreHintEmbeddingsHandler:
    """DL-78: stores vectors on hints; a deleted or unknown hint is skipped (it may have changed meanwhile)."""

    async def handle(self, command: StoreHintEmbeddingsCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        for hint_id, embedding in command.embeddings.items():
            current = await hc.uow.hints.get(hint_id)
            if not current.is_success or current.value is None or current.value.lifecycle is not Lifecycle.ACTIVE:
                continue
            if current.value.embedding_json == embedding:
                continue
            saved = await hc.writer.update("hints", current.value, dataclasses.replace(current.value,
                                                                                     embedding_json=embedding))
            if not saved.is_success:
                return saved.propagate()
        return _OK


class CreateEquivalenceGroupHandler:
    """`create_equivalence_group` (FR-CLS-9): a named group and one member per distinct normalized text.
    VAL-5: the name is not taken by an active group; at least one text (DL-155: one text is a product's display
    name, set by renaming it)."""

    _MAX_TEXTS = 50

    def __init__(self, normalizer: TextNormalizer) -> None:
        self._normalizer = normalizer

    async def handle(self, command: CreateEquivalenceGroupCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        name = command.group_name.strip()
        texts = list(dict.fromkeys(t for t in (self._normalizer.normalize(x) for x in command.item_texts) if t))
        if not name or len(name) > 80:
            return self._invalid("A group needs a name of up to 80 characters.")
        if not 1 <= len(texts) <= self._MAX_TEXTS:
            return self._invalid(f"A group needs between 1 and {self._MAX_TEXTS} different product texts.")
        groups = await hc.uow.equivalences.find(Filter.where(lifecycle=Lifecycle.ACTIVE))
        if not groups.is_success:
            return groups.propagate()
        wanted = self._normalizer.normalize(name)
        if any(self._normalizer.normalize(g.name) == wanted for g in groups.value):
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("name_taken", "A group with this name exists."))
        group = EquivalenceGroup(id=hc.ids.new_id(), name=hc.mask(name) or name)
        added = await hc.writer.add("equivalences", group)
        if not added.is_success:
            return added.propagate()
        for text in texts:
            member = await hc.writer.add("equivalence_members",
                                         EquivalenceMember(id=hc.ids.new_id(), group_id=group.id, item_text_norm=text))
            if not member.is_success:
                return member.propagate()
        return _OK

    @staticmethod
    def _invalid(message: str) -> Result[None, ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", message))


class UpdateEquivalenceGroupHandler:
    """DL-122: rename an active group (not to another active group's name) or replace its product texts (2 to 50
    different ones). Members that stay are untouched; removed ones are deleted with audit, so undo restores them."""

    def __init__(self, normalizer: TextNormalizer) -> None:
        self._normalizer = normalizer

    async def handle(self, command: UpdateEquivalenceGroupCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        current = await hc.require("equivalences", command.equivalence_group_id)
        if not current.is_success:
            return current.propagate()
        group = current.value
        if group.lifecycle is not Lifecycle.ACTIVE:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("not_active", "This group was removed."))
        if command.group_name is not None:
            name = command.group_name.strip()
            if not name or len(name) > 80:
                return CreateEquivalenceGroupHandler._invalid("A group needs a name of up to 80 characters.")
            groups = await hc.uow.equivalences.find(Filter.where(lifecycle=Lifecycle.ACTIVE))
            if not groups.is_success:
                return groups.propagate()
            wanted = self._normalizer.normalize(name)
            if any(g.id != group.id and self._normalizer.normalize(g.name) == wanted for g in groups.value):
                return Result.fail(ErrorType.CONFLICT, ErrorDetail("name_taken", "A group with this name exists."))
            masked = hc.mask(name) or name
            if masked != group.name:
                updated = await hc.writer.update("equivalences", group, dataclasses.replace(group, name=masked))
                if not updated.is_success:
                    return updated.propagate()
        if command.item_texts is None:
            return _OK
        texts = list(dict.fromkeys(t for t in (self._normalizer.normalize(x) for x in command.item_texts) if t))
        if not 1 <= len(texts) <= CreateEquivalenceGroupHandler._MAX_TEXTS:
            return CreateEquivalenceGroupHandler._invalid(
                f"A group needs between 1 and {CreateEquivalenceGroupHandler._MAX_TEXTS} different product texts.")
        members = await hc.uow.equivalence_members.find(Filter.where(group_id=group.id))
        if not members.is_success:
            return members.propagate()
        have = {m.item_text_norm: m for m in members.value}
        for text, member in have.items():
            if text not in texts:
                removed = await hc.writer.remove("equivalence_members", member)
                if not removed.is_success:
                    return removed.propagate()
        for text in texts:
            if text not in have:
                added = await hc.writer.add("equivalence_members",
                                            EquivalenceMember(id=hc.ids.new_id(), group_id=group.id, item_text_norm=text))
                if not added.is_success:
                    return added.propagate()
        return _OK


class DeleteEquivalenceGroupHandler:
    """`delete_equivalence_group` (FR-CLS-9 reversible): soft delete; members stay with it, so undo brings
    the whole group back."""

    async def handle(self, command: DeleteEquivalenceGroupCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        current = await hc.require("equivalences", command.equivalence_group_id)
        if not current.is_success:
            return current.propagate()
        if current.value.lifecycle is Lifecycle.DELETED:
            return _OK
        deleted = await hc.writer.set_lifecycle("equivalences", current.value, Lifecycle.DELETED,
                                                AuditAction.SOFT_DELETE)
        return deleted if not deleted.is_success else _OK
