from __future__ import annotations

import dataclasses
import logging
from typing import Any

from app.application.automatic.agent_decider import AgentDecider, DecisionQuestion
from app.application.matching.registration_matcher import RegistrationMatcher, RoutedRegistration
from app.application.operations.audited_writer import AuditedWriter
from app.application.operations.command_dispatcher import CommandDispatcher
from app.application.operations.commands.command_serializer import CommandSerializer
from app.application.operations.commands.movements import AttachEvidenceCommand, NewMovement, RegisterMovementsCommand
from app.application.operations.commands.review import DecideReviewCommand, DecisionChoice
from app.application.operations.context import Context, OperationResult, OperationStatus
from app.application.operations.handler_context import HandlerContext
from app.application.operations.mode_authorizer import Decision, ModeAuthorizer
from app.application.review.review_item_factory import ReviewItemFactory
from app.application.review.card_invalidator import CardInvalidator
from app.application.review.review_queries import ReviewQueries
from app.domain.models.audit import OperationGroup
from app.domain.models.enums import (Actor, AuditAction, Mode, MovementType, ReviewKind, ReviewStatus, TriggerType,
                                     ValueStatus)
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

_logger = logging.getLogger(__name__)


class OperationsService:
    """THE write path (INV-5, NFR-2, rule 1). Every change to financial data goes through `execute`.

    Steps (operations.md §1): authorize by mode → run the command's handler, which
    validates (VAL-1–7) → either commit with audit entries under one operation group,
    or, for a proposal, discard it and open a review item instead (DL-9) → publish events.
    A failed command writes nothing (VAL-7).
    """

    def __init__(
        self, units: IUnitOfWorkFactory, dispatcher: CommandDispatcher, authorizer: ModeAuthorizer,
        review_items: ReviewItemFactory, serializer: CommandSerializer, events: IEventBus,
        validator: MovementValidator, masker: CardNumberMasker, codec: DataclassCodec, clock: Clock, ids: IdGenerator,
        cards: ReviewQueries, invalidator: CardInvalidator, matcher: RegistrationMatcher, decider: AgentDecider,
    ) -> None:
        self._matcher = matcher
        self._decider = decider
        self._units = units
        self._dispatcher = dispatcher
        self._authorizer = authorizer
        self._review_items = review_items
        self._serializer = serializer
        self._events = events
        self._validator = validator
        self._masker = masker
        self._codec = codec
        self._clock = clock
        self._ids = ids
        self._cards = cards
        self._invalidator = invalidator

    async def execute(self, command: Any, ctx: Context) -> Result[OperationResult, ErrorDetail]:
        if isinstance(command, RegisterMovementsCommand) and ctx.actor is not Actor.SYSTEM:
            return await self._register_matched(command, ctx)
        return await self._execute(command, ctx)

    async def _register_matched(self, command: RegisterMovementsCommand,
                                ctx: Context) -> Result[OperationResult, ErrorDetail]:
        """FR-DUP-1, operations.md §4: matching runs before anything is written. Duplicates are dropped and
        reported; an exact match becomes `attach_evidence`; an uncertain one becomes an `uncertain_match`
        card in every mode (DL-67); the rest goes through the mode rules as usual. A chosen card option
        runs through `resolve_review` and is not matched again."""
        async with self._units.read() as uow:
            settings = await uow.settings.get()
            if not settings.is_success:
                return settings
            mode = settings.value.mode if settings.value else Mode.PILOT
            decision = self._authorizer.before(command, ctx, mode)
            if not decision.is_success:
                return decision
            # FR-MOV-3, DL-67: a refund or reimbursement that may belong to several expenses is one card
            # (which one?) in every mode; it is registered when the owner chooses.
            # FR-EXT-5, DL-94: a movement whose type is unclear is never registered; a card asks which type.
            unclear = [m for m in command.movements if m.type_status is ValueStatus.PENDING]
            known = [m for m in command.movements if m.type_status is not ValueStatus.PENDING]
            ask_which = [m for m in known if len(set(m.links_to)) > 1]
            rest = [m for m in known if len(set(m.links_to)) <= 1]
            routed = await self._matcher.route(RegisterMovementsCommand(movements=rest), uow, settings.value)
        if not routed.is_success:
            return routed
        plan = routed.value
        remaining = plan.command()
        done: Result[OperationResult, ErrorDetail] | None = None
        if remaining is not None:
            done = await self._execute(remaining, ctx)
            if not done.is_success:
                return done
        asked: list[str] = []
        decisions: list[dict[str, Any]] = []
        automatic = mode is Mode.AUTOMATIC and ctx.actor is Actor.AGENT
        if plan.uncertain or ask_which or unclear:
            opened = await self._ask(plan, ask_which, ctx, mode, unclear)
            if not opened.is_success:
                return opened
            asked = opened.value
            if automatic:
                # FR-DUP-4, FR-MOV-3, DL-101: Automatic settles the "which one?" cards itself (never unclear types)
                decidable = asked[:len(plan.uncertain) + len(ask_which)]
                decisions = await self._settle(decidable, ctx)
                settled = {i for d in decisions for i in d["review_item_ids"]}
                asked = [i for i in asked if i not in settled]
        if automatic:
            # FR-CLS-7: the classification cards this write opened, directly or through a decision, are settled too
            opened_here = [*(done.value.review_item_ids if done is not None else ()),
                           *(i for d in decisions for i in d.pop("opened", []))]
            classified = await self._classify_suggested(opened_here, ctx)
            decisions += classified
            settled = {i for d in classified for i in d["review_item_ids"]}
            asked += [i for i in opened_here if i not in settled and i not in asked]
            if done is not None:
                done = Result.ok(dataclasses.replace(done.value, review_item_ids=()))
        report: dict[str, Any] = {"matching": plan.report()}
        if decisions:
            report["decisions"] = decisions
        if done is None:
            status = (OperationStatus.COMMITTED if decisions else
                      OperationStatus.PROPOSED if asked else OperationStatus.NO_CHANGE)
            group = decisions[0]["group_id"] if decisions else None
            return Result.ok(OperationResult(status=status, mode=mode, group_id=group,
                                             review_item_ids=tuple(asked), details=report))
        return Result.ok(dataclasses.replace(done.value, review_item_ids=done.value.review_item_ids + tuple(asked),
                                             details={**done.value.details, **report}))

    async def _settle(self, review_item_ids: list[str], ctx: Context) -> list[dict[str, Any]]:
        """DL-101, DL-103: the agent chooses among the options of each card, seen as the owner would see it. Each
        choice runs in its own group (one tap to undo it). A card without a usable choice stays open, as in Pilot."""
        if not review_item_ids:
            return []
        cards = await self._cards.cards(review_item_ids)
        if not cards.is_success:
            return []
        questions = [DecisionQuestion(c["id"], f"{c['title']} {c['body']}".strip(),
                                      {o["id"]: o["label"] for o in c["options"]}) for c in cards.value]
        chosen = await self._decider.decide(questions)
        if not chosen.is_success:
            return []
        decisions: list[dict[str, Any]] = []
        for review_item_id in review_item_ids:
            option_id = chosen.value.get(review_item_id)
            if option_id is None:
                continue
            done = await self._execute(DecideReviewCommand(
                choices=[DecisionChoice(review_item_id=review_item_id, option_id=option_id)]), ctx)
            if done.is_success and done.value.group_id:
                decisions.append({"kind": "match", "review_item_ids": [review_item_id], "option_id": option_id,
                                  "group_id": done.value.group_id, "opened": list(done.value.review_item_ids)})
        return decisions

    async def _classify_suggested(self, review_item_ids: list[str], ctx: Context) -> list[dict[str, Any]]:
        """FR-CLS-7, DL-101, DL-103: in Automatic every open classification card with a suggestion (a hint, or the
        agent's own choice) is applied as the agent's, one group per movement; cards without one stay open."""
        if not review_item_ids:
            return []
        async with self._units.read() as uow:
            found = await uow.review_items.find(Filter.where(kind=ReviewKind.CLASSIFICATION, status=ReviewStatus.OPEN))
        if not found.is_success:
            return []
        wanted = set(review_item_ids)
        by_movement: dict[str, list[str]] = {}
        for item in found.value:
            if item.id in wanted and item.subject_json.get("suggested_category_id"):
                by_movement.setdefault(str(item.subject_json.get("movement_id")), []).append(item.id)
        decisions: list[dict[str, Any]] = []
        for movement_id, ids in by_movement.items():
            done = await self._execute(DecideReviewCommand(
                choices=[DecisionChoice(review_item_id=i, option_id="suggested") for i in ids]), ctx)
            if done.is_success and done.value.group_id:
                decisions.append({"kind": "classification", "review_item_ids": ids, "movement_id": movement_id,
                                  "group_id": done.value.group_id})
            elif not done.is_success:
                _logger.warning("classification_not_applied", extra={"fields": {"code": done.error_details.code}})
        return decisions

    async def _ask(self, plan: RoutedRegistration, which: list[NewMovement], ctx: Context,
                   mode: Mode, unclear: list[NewMovement] | None = None) -> Result[list[str], ErrorDetail]:
        """One `uncertain_match` card per uncertain movement: "same purchase as …" (attach) per candidate,
        and "separate purchase" (register with `separate_override`, never matched with them again, DL-65)."""
        async with self._units.begin() as uow:
            meta = await uow.meta.get()
            if not meta.is_success:
                return meta
            writer = self._writer(uow, Context(Actor.SYSTEM, ctx.trigger_type, ctx.trigger_id), mode)
            ids: list[str] = []
            for question in plan.uncertain:
                candidates = list(question.candidate_ids)
                separate = dataclasses.replace(question.movement, separate_override=True,
                                               separate_from=list(dict.fromkeys([*question.movement.separate_from,
                                                                                 *candidates])))
                options = [{"id": "same" if len(candidates) == 1 else f"same_{n}", "label": "Same purchase",
                            "movement_id": candidate,
                            "operation": self._mask_json(self._serializer.to_json(
                                AttachEvidenceCommand(movement_id=candidate, incoming=question.movement)))}
                           for n, candidate in enumerate(candidates, start=1)]
                options.append({"id": "separate", "label": "Separate purchase", "operation": self._mask_json(
                    self._serializer.to_json(RegisterMovementsCommand(movements=[separate])))})
                incoming = self._mask_json(self._serializer.to_json(
                    RegisterMovementsCommand(movements=[question.movement])))["movements"][0]
                item = self._review_items.uncertain_match(incoming, candidates, options,
                                                          meta.value.data_version + 1, ctx.trigger_id)
                added = await writer.add("review_items", item)   # DL-10: system record, audited
                if not added.is_success:
                    return added
                ids.append(item.id)
            for movement in which:
                candidates = list(dict.fromkeys(movement.links_to))
                register = lambda links: self._mask_json(self._serializer.to_json(  # noqa: E731
                    RegisterMovementsCommand(movements=[dataclasses.replace(movement, links_to=links)])))
                options = [{"id": f"link_{n}", "label": "For this one", "movement_id": candidate,
                            "operation": register([candidate])} for n, candidate in enumerate(candidates, start=1)]
                options.append({"id": "none", "label": "None of these", "operation": register([])})
                incoming = register([])["movements"][0]
                item = self._review_items.ambiguous_reference(incoming, candidates, options,
                                                              meta.value.data_version + 1, ctx.trigger_id)
                added = await writer.add("review_items", item)
                if not added.is_success:
                    return added
                ids.append(item.id)
            for movement in unclear or []:
                def as_type(kind: MovementType) -> dict[str, Any]:
                    chosen = dataclasses.replace(movement, type=kind, type_status=ValueStatus.CONFIRMED,
                                                 suggested_category_id=movement.suggested_category_id
                                                 if kind is MovementType.EXPENSE else None)
                    return self._mask_json(self._serializer.to_json(RegisterMovementsCommand(movements=[chosen])))
                options = [{"id": "as_expense", "label": "Expense", "operation": as_type(MovementType.EXPENSE)},
                           {"id": "as_income", "label": "Income", "operation": as_type(MovementType.INCOME)}]
                incoming = self._mask_json(self._serializer.to_json(
                    RegisterMovementsCommand(movements=[movement])))["movements"][0]
                item = self._review_items.unclear_type(incoming, options, meta.value.data_version + 1, ctx.trigger_id)
                added = await writer.add("review_items", item)
                if not added.is_success:
                    return added
                ids.append(item.id)
            group = OperationGroup(id=writer.group_id, label=None, actor=Actor.SYSTEM, mode=mode,
                                   at=self._clock.now())
            added_group = await uow.operation_groups.add(group)
            if not added_group.is_success:
                return added_group
            open_count = await self._open_review_count(uow)
            committed = await uow.commit()
            if not committed.is_success:
                return committed
        await self._publish(writer, committed.value, open_count)
        return Result.ok(ids)

    async def _execute(self, command: Any, ctx: Context) -> Result[OperationResult, ErrorDetail]:
        proposal_reason: str | None = None
        committed: Result[tuple[OperationResult, int | None, list[tuple[str, int]]], ErrorDetail] | None = None
        async with self._units.begin() as uow:
            settings = await uow.settings.get()
            if not settings.is_success:
                return settings
            mode = settings.value.mode if settings.value else Mode.PILOT
            decision = self._authorizer.before(command, ctx, mode)
            if not decision.is_success:
                return decision

            writer = self._writer(uow, ctx, mode)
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
                await self._publish(writer, committed.value[0].data_version or 0, committed.value[1],
                                    committed.value[2])
            return committed if not committed.is_success else Result.ok(committed.value[0])
        return await self._propose(command, ctx, mode, proposal_reason)

    # ---- execution -----------------------------------------------------------------

    async def _commit(self, uow: IUnitOfWork, writer: AuditedWriter, hc: HandlerContext, ctx: Context,
                      mode: Mode) -> Result[tuple[OperationResult, int | None, list[tuple[str, int]]], ErrorDetail]:
        """Returns the result, the new open count when review items changed, and the cards made outdated
        (for events)."""
        if not writer.entries:
            return Result.ok((OperationResult(status=OperationStatus.NO_CHANGE, mode=mode), None, []))
        outdated = await self._invalidator.bump(uow, writer)   # DL-52, before follow-ups are opened
        if not outdated.is_success:
            return outdated
        meta = await uow.meta.get()
        if not meta.is_success:
            return meta
        review_ids: list[str] = []
        message_id = ctx.trigger_id
        if hc.follow_ups and ctx.trigger_type is TriggerType.REVIEW and ctx.trigger_id:
            # DL-63: a card born from a tap belongs to the message the tapped card came from
            tapped = await uow.review_items.get(ctx.trigger_id)
            if not tapped.is_success:
                return tapped
            message_id = tapped.value.message_id if tapped.value is not None else None
        for follow_up in hc.follow_ups:   # date_check (VAL-3, DL-6), total_mismatch (VAL-4)
            item = self._review_items.follow_up(follow_up, meta.value.data_version + 1, message_id)
            added = await writer.add("review_items", item, actor=Actor.SYSTEM)   # DL-10
            if not added.is_success:
                return added
            review_ids.append(item.id)
        summary = writer.summary()
        group = OperationGroup(id=writer.group_id, label=ctx.group_label, actor=ctx.actor, mode=mode,
                               summary_json=self._codec.to_dict(summary), at=self._clock.now())
        added_group = await uow.operation_groups.add(group)
        if not added_group.is_success:
            return added_group
        touched_reviews = review_ids or any(e.record_type == "review_item" for e in writer.entries)
        open_count = await self._open_review_count(uow) if touched_reviews else None
        committed = await uow.commit()
        if not committed.is_success:
            return committed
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
                return meta
            item = self._review_items.proposal(self._authorizer.proposal_kind(command),
                                               self._mask_json(self._serializer.to_json(command)), meta.value.data_version + 1,
                                               ctx.trigger_id, reason)
            writer = self._writer(uow, Context(Actor.SYSTEM, ctx.trigger_type, ctx.trigger_id), mode)
            added = await writer.add("review_items", item)   # DL-10: system record, audited
            if not added.is_success:
                return added
            group = OperationGroup(id=writer.group_id, label=None, actor=Actor.SYSTEM, mode=mode,
                                   at=self._clock.now())
            added_group = await uow.operation_groups.add(group)
            if not added_group.is_success:
                return added_group
            open_count = await self._open_review_count(uow)
            committed = await uow.commit()
            if not committed.is_success:
                return committed
        await self._publish(writer, committed.value, open_count)
        return Result.ok(OperationResult(status=OperationStatus.PROPOSED, mode=mode, group_id=group.id,
                                         data_version=committed.value, review_item_ids=(item.id,)))

    def _preview(self, writer: AuditedWriter, hc: HandlerContext, mode: Mode) -> OperationResult:
        changes = tuple({"record_type": e.record_type, "record_id": e.record_id, "action": e.action.value,
                         "before": e.before_json, "after": e.after_json} for e in writer.entries)
        return OperationResult(status=OperationStatus.PREVIEW, mode=mode, summary=writer.summary(),
                               changes=changes, details=dict(hc.report))

    # ---- helpers -------------------------------------------------------------------

    def _writer(self, uow: IUnitOfWork, ctx: Context, mode: Mode) -> AuditedWriter:
        return AuditedWriter(uow, self._codec, self._clock, self._ids, self._ids.new_id(), ctx.actor, mode,
                             ctx.trigger_type, ctx.trigger_id)

    _ID_LISTS = ("links_to", "separate_from")   # movement ids without an `_ids` suffix (FR-MOV-2, DL-65)

    def _mask_json(self, value: Any, key: str = "") -> Any:
        """INV-10 for a stored command: every free-text value is masked. Ids are left alone (a UUID
        with dashes could look like a card number to the masker)."""
        if isinstance(value, dict):
            return {k: self._mask_json(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [self._mask_json(v, key) for v in value]
        if isinstance(value, str) and not (key == "id" or key.endswith(("_id", "_ids")) or key in self._ID_LISTS
                                           or key == "command"):
            return self._masker.mask(value)
        return value

    async def _open_review_count(self, uow: IUnitOfWork) -> int | None:
        found = await uow.review_items.find(Filter.where(status=ReviewStatus.OPEN))
        return len(found.value) if found.is_success else None

    async def _publish(self, writer: AuditedWriter, data_version: int, open_reviews: int | None,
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
