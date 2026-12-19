from __future__ import annotations

import dataclasses
from typing import Any

from app.application.operations.audited_writer import AuditedWriter
from app.application.operations.command_dispatcher import CommandDispatcher
from app.application.operations.commands.command_serializer import CommandSerializer
from app.application.operations.context import Context, OperationResult, OperationStatus
from app.application.operations.handler_context import HandlerContext
from app.application.operations.mode_authorizer import Decision, ModeAuthorizer
from app.application.operations.stored_command_masker import StoredCommandMasker
from app.application.review.card_invalidator import CardInvalidator
from app.application.review.review_item_factory import ReviewItemFactory
from app.application.review.review_queries import ReviewQueries
from app.domain.models.audit import OperationGroup
from app.domain.models.enums import Actor, AuditAction, Mode, ReviewKind, ReviewStatus, TriggerType
from app.domain.models.events import DomainEvent, EventType
from app.domain.models.filter import Filter
from app.domain.rules.card_number_masker import CardNumberMasker
from app.domain.rules.movement_validator import MovementValidator
from app.ports.events import IEventBus
from app.ports.persistence import IUnitOfWork, IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.dataclass_codec import DataclassCodec
from app.shared.id_generator import IdGenerator
from app.shared.result import ErrorDetail, Result


class OperationExecutor:
    """Runs one command (operations.md §1): authorize by mode → run its handler, which validates (VAL-1–7) →
    either commit with audit entries under one operation group, or, for a proposal, discard it and open a
    review item instead (DL-9) → publish events. A failed command writes nothing (VAL-7)."""

    def __init__(
        self, units: IUnitOfWorkFactory, dispatcher: CommandDispatcher, authorizer: ModeAuthorizer,
        review_items: ReviewItemFactory, serializer: CommandSerializer, events: IEventBus,
        validator: MovementValidator, masker: CardNumberMasker, codec: DataclassCodec, clock: Clock, ids: IdGenerator,
        cards: ReviewQueries, invalidator: CardInvalidator,
    ) -> None:
        self._units = units
        self._dispatcher = dispatcher
        self._authorizer = authorizer
        self._review_items = review_items
        self._serializer = serializer
        self._events = events
        self._validator = validator
        self._masker = masker
        self._command_masker = StoredCommandMasker(masker)
        self._codec = codec
        self._clock = clock
        self._ids = ids
        self._cards = cards
        self._invalidator = invalidator

    async def execute(self, command: Any, ctx: Context) -> Result[OperationResult, ErrorDetail]:
        proposal_reason: str | None = None
        committed: Result[tuple[OperationResult, int | None, list[tuple[str, int]]], ErrorDetail] | None = None
        async with self._units.begin() as uow:
            settings = await uow.settings.get()
            if not settings.is_success:
                return settings.propagate()
            mode = settings.value.mode if settings.value else Mode.PILOT
            decision = self._authorizer.before(command, ctx, mode)
            if not decision.is_success:
                return decision.propagate()

            writer = self.writer(uow, ctx, mode)
            hc = HandlerContext(uow=uow, writer=writer, settings=settings.value, actor=ctx.actor, mode=mode,
                                clock=self._clock, ids=self._ids, codec=self._codec, validator=self._validator,
                                masker=self._masker)
            handled = await self._dispatcher.run(command, hc)
            if handled.is_success and getattr(command, "preview", False):
                return Result.ok(self._preview(writer, hc, mode))   # FR-EDT-4: leave without committing
            if not handled.is_success:
                if not self._authorizer.propose_instead_of_failing(command, ctx, mode, handled.error_details):
                    return handled                       # VAL-7: nothing is committed
                proposal_reason = handled.error_details.code
            elif decision.value is Decision.EXECUTE:
                committed = await self._commit(uow, writer, hc, ctx, mode)
            # A proposal: leave this unit of work without committing (DL-9).
        if committed is not None:
            # Events go out after the unit of work is closed and its lock released.
            if committed.is_success and committed.value[0].status is OperationStatus.COMMITTED:
                await self.publish(writer, committed.value[0].data_version or 0, committed.value[1],
                                    committed.value[2])
            return committed if not committed.is_success else Result.ok(committed.value[0])
        return await self._propose(command, ctx, mode, proposal_reason)

    # ---- execution -----------------------------------------------------------------

    async def _open_mismatches(self, uow: IUnitOfWork, writer: AuditedWriter,
                               hc: HandlerContext) -> Result[set[str], ErrorDetail]:
        """DL-184, VAL-4: the movements with an open `total_mismatch` card. A card whose movement now adds up closes,
        resolved by the system, so one movement never holds two such cards and a fixed one does not wait."""
        found = await uow.review_items.find(Filter.where(status=ReviewStatus.OPEN, kind=ReviewKind.TOTAL_MISMATCH))
        if not found.is_success:
            return found.propagate()
        still_open: set[str] = set()
        for card in found.value:
            movement_id = str(card.subject_json.get("movement_id") or "")
            if movement_id not in hc.balanced:
                still_open.add(movement_id)
                continue
            now = self._clock.now()
            closed = dataclasses.replace(card, status=ReviewStatus.RESOLVED, resolved_at=now, updated_at=now,
                                         resolution_json={"decision": "balanced", "decided_by": "system"})
            saved = await writer.update("review_items", card, closed, actor=Actor.SYSTEM)   # DL-10
            if not saved.is_success:
                return saved.propagate()
        return Result.ok(still_open)

    async def _commit(self, uow: IUnitOfWork, writer: AuditedWriter, hc: HandlerContext, ctx: Context,
                      mode: Mode) -> Result[tuple[OperationResult, int | None, list[tuple[str, int]]], ErrorDetail]:
        """Returns the result, the new open count when review items changed, and the cards made outdated
        (for events)."""
        if not writer.entries:
            return Result.ok((OperationResult(status=OperationStatus.NO_CHANGE, mode=mode), None, []))
        outdated = await self._invalidator.bump(uow, writer)   # DL-52, before follow-ups are opened
        if not outdated.is_success:
            return outdated.propagate()
        meta = await uow.meta.get()
        if not meta.is_success:
            return meta.propagate()
        review_ids: list[str] = []
        message_id = ctx.trigger_id
        if hc.follow_ups and ctx.trigger_type is TriggerType.REVIEW and ctx.trigger_id:
            # DL-63: a card born from a tap belongs to the message the tapped card came from
            tapped = await uow.review_items.get(ctx.trigger_id)
            if not tapped.is_success:
                return tapped.propagate()
            message_id = tapped.value.message_id if tapped.value is not None else None
        mismatches = await self._open_mismatches(uow, writer, hc)
        if not mismatches.is_success:
            return mismatches.propagate()
        for follow_up in hc.follow_ups:   # date_check (VAL-3, DL-6), total_mismatch (VAL-4)
            if follow_up.kind is ReviewKind.TOTAL_MISMATCH and follow_up.subject.get("movement_id") in mismatches.value:
                continue   # DL-184: its open card already asks, and was made outdated above
            item = self._review_items.follow_up(follow_up, meta.value.data_version + 1, message_id)
            added = await writer.add("review_items", item, actor=Actor.SYSTEM)   # DL-10
            if not added.is_success:
                return added.propagate()
            review_ids.append(item.id)
        summary = writer.summary()
        group = OperationGroup(id=writer.group_id, label=ctx.group_label, actor=ctx.actor, mode=mode,
                               summary_json=self._codec.to_dict(summary), at=self._clock.now())
        added_group = await uow.operation_groups.add(group)
        if not added_group.is_success:
            return added_group.propagate()
        touched_reviews = review_ids or any(e.record_type == "review_item" for e in writer.entries)
        open_count = await self.open_review_count(uow) if touched_reviews else None
        committed = await uow.commit()
        if not committed.is_success:
            return committed.propagate()
        return Result.ok((OperationResult(
            status=OperationStatus.COMMITTED, mode=mode, group_id=group.id, data_version=committed.value,
            created_ids=writer.created_ids(), updated_ids=writer.updated_ids(),
            review_item_ids=tuple(review_ids), summary=summary, details=dict(hc.report)), open_count,
            outdated.value))

    async def _propose(self, command: Any, ctx: Context, mode: Mode,
                       reason: str | None) -> Result[OperationResult, ErrorDetail]:
        """Pilot agent writes, agent account/category creation (every mode), agent VAL-2 overruns (DL-8)."""
        async with self._units.begin() as uow:
            meta = await uow.meta.get()
            if not meta.is_success:
                return meta.propagate()
            item = self._review_items.proposal(self._authorizer.proposal_kind(command),
                                               self._command_masker.mask(self._serializer.to_json(command)), meta.value.data_version + 1,
                                               ctx.trigger_id, reason)
            writer = self.writer(uow, Context(Actor.SYSTEM, ctx.trigger_type, ctx.trigger_id), mode)
            added = await writer.add("review_items", item)   # DL-10: system record, audited
            if not added.is_success:
                return added.propagate()
            group = OperationGroup(id=writer.group_id, label=None, actor=Actor.SYSTEM, mode=mode,
                                   at=self._clock.now())
            added_group = await uow.operation_groups.add(group)
            if not added_group.is_success:
                return added_group.propagate()
            open_count = await self.open_review_count(uow)
            committed = await uow.commit()
            if not committed.is_success:
                return committed.propagate()
        await self.publish(writer, committed.value, open_count)
        return Result.ok(OperationResult(status=OperationStatus.PROPOSED, mode=mode, group_id=group.id,
                                         data_version=committed.value, review_item_ids=(item.id,)))

    def _preview(self, writer: AuditedWriter, hc: HandlerContext, mode: Mode) -> OperationResult:
        changes = tuple({"record_type": e.record_type, "record_id": e.record_id, "action": e.action.value,
                         "before": e.before_json, "after": e.after_json} for e in writer.entries)
        return OperationResult(status=OperationStatus.PREVIEW, mode=mode, summary=writer.summary(),
                               changes=changes, details=dict(hc.report))

    # ---- shared with RegistrationWorkflow, which writes its cards in units of work of its own --------------

    def writer(self, uow: IUnitOfWork, ctx: Context, mode: Mode) -> AuditedWriter:
        return AuditedWriter(uow, self._codec, self._clock, self._ids, self._ids.new_id(), ctx.actor, mode,
                             ctx.trigger_type, ctx.trigger_id)

    async def open_review_count(self, uow: IUnitOfWork) -> int | None:
        found = await uow.review_items.find(Filter.where(status=ReviewStatus.OPEN))
        return len(found.value) if found.is_success else None

    async def publish(self, writer: AuditedWriter, data_version: int, open_reviews: int | None,
                       outdated: list[tuple[str, int]] | None = None) -> None:
        """NFR-11: `record_changed` per record; `card_created` / `card_updated` with the card as it is now
        for each review item written; `review_count_changed` when review items changed (DL-24)."""
        seen: set[tuple[str, str]] = set()
        created: list[str] = []
        updated: list[str] = []
        for entry in writer.entries:
            key = (entry.record_type, entry.record_id)
            if key in seen:
                continue
            seen.add(key)
            await self._events.publish(DomainEvent(EventType.RECORD_CHANGED, {
                "record_type": entry.record_type, "record_id": entry.record_id, "data_version": data_version}))
            if entry.record_type == "review_item":
                (created if entry.action is AuditAction.CREATE else updated).append(entry.record_id)
        for card_id, version in outdated or []:
            await self._events.publish(DomainEvent(EventType.CARD_OUTDATED,
                                                   {"card_id": card_id, "current_version": version}))
        cards = await self._cards.cards(created + updated)
        for card in cards.value if cards.is_success else []:
            kind = EventType.CARD_CREATED if card["id"] in created else EventType.CARD_UPDATED
            await self._events.publish(DomainEvent(kind, {"card": card}))
        if open_reviews is not None:
            await self._events.publish(DomainEvent(EventType.REVIEW_COUNT_CHANGED, {"open": open_reviews}))
