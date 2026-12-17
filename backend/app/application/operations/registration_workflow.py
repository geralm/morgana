from __future__ import annotations

import dataclasses
import logging
from typing import Any

from app.application.automatic.agent_decider import AgentDecider, DecisionQuestion
from app.application.matching.registration_matcher import RegistrationMatcher, RoutedRegistration
from app.application.operations.commands.command_serializer import CommandSerializer
from app.application.operations.commands.movements import AttachEvidenceCommand, NewMovement, RegisterMovementsCommand
from app.application.operations.commands.review import DecideReviewCommand, DecisionChoice
from app.application.operations.context import Context, OperationResult, OperationStatus
from app.application.operations.mode_authorizer import ModeAuthorizer
from app.application.operations.operation_executor import OperationExecutor
from app.application.operations.stored_command_masker import StoredCommandMasker
from app.application.review.cards.card_message import CardValues
from app.application.review.review_item_factory import ReviewItemFactory
from app.application.review.review_queries import ReviewQueries
from app.domain.models.audit import OperationGroup
from app.domain.models.enums import Actor, Mode, MovementType, ReviewKind, ReviewStatus, ValueStatus
from app.domain.models.filter import Filter
from app.domain.rules.card_number_masker import CardNumberMasker
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.result import ErrorDetail, Result

_logger = logging.getLogger(__name__)


class RegistrationWorkflow:
    """New movements from the owner or the agent (FR-DUP-1, operations.md §4): matching runs before anything is
    written, the cards that ask "which one?" are opened, and in Automatic the agent settles them (DL-101).
    Every write still runs through `OperationExecutor` (rule 1)."""

    def __init__(self, units: IUnitOfWorkFactory, executor: OperationExecutor, authorizer: ModeAuthorizer,
                 matcher: RegistrationMatcher, decider: AgentDecider, review_items: ReviewItemFactory,
                 serializer: CommandSerializer, masker: CardNumberMasker, cards: ReviewQueries, clock: Clock) -> None:
        self._units = units
        self._executor = executor
        self._authorizer = authorizer
        self._matcher = matcher
        self._decider = decider
        self._review_items = review_items
        self._serializer = serializer
        self._command_masker = StoredCommandMasker(masker)
        self._cards = cards
        self._clock = clock

    async def register(self, command: RegisterMovementsCommand, ctx: Context) -> Result[OperationResult, ErrorDetail]:
        """FR-DUP-1, operations.md §4: matching runs before anything is written. Duplicates are dropped and
        reported; an exact match becomes `attach_evidence`; an uncertain one becomes an `uncertain_match`
        card in every mode (DL-67); the rest goes through the mode rules as usual. A chosen card option
        runs through `resolve_review` and is not matched again."""
        async with self._units.read() as uow:
            settings = await uow.settings.get()
            if not settings.is_success:
                return settings.propagate()
            mode = settings.value.mode if settings.value else Mode.PILOT
            decision = self._authorizer.before(command, ctx, mode)
            if not decision.is_success:
                return decision.propagate()
            # FR-MOV-3, DL-67: a refund or reimbursement that may belong to several expenses is one card
            # (which one?) in every mode; it is registered when the owner chooses.
            # FR-EXT-5, DL-94: a movement whose type is unclear is never registered; a card asks which type.
            unclear = [m for m in command.movements if m.type_status is ValueStatus.PENDING]
            known = [m for m in command.movements if m.type_status is not ValueStatus.PENDING]
            ask_which = [m for m in known if len(set(m.links_to)) > 1]
            rest = [m for m in known if len(set(m.links_to)) <= 1]
            routed = await self._matcher.route(RegisterMovementsCommand(movements=rest), uow, settings.value)
        if not routed.is_success:
            return routed.propagate()
        plan = routed.value
        remaining = plan.command()
        done: Result[OperationResult, ErrorDetail] | None = None
        if remaining is not None:
            done = await self._executor.execute(remaining, ctx)
            if not done.is_success:
                return done.propagate()
        asked: list[str] = []
        decisions: list[dict[str, Any]] = []
        automatic = mode is Mode.AUTOMATIC and ctx.actor.acts_for_agent
        if plan.uncertain or ask_which or unclear:
            opened = await self._ask(plan, ask_which, ctx, mode, unclear)
            if not opened.is_success:
                return opened.propagate()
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
        questions = [DecisionQuestion(c["id"], f"{CardValues.for_agent(c['title'])} {CardValues.for_agent(c['body'])}",
                                      {o["id"]: CardValues.for_agent(o["label"]) for o in c["options"]})
                     for c in cards.value]
        chosen = await self._decider.decide(questions)
        if not chosen.is_success:
            return []
        decisions: list[dict[str, Any]] = []
        for review_item_id in review_item_ids:
            option_id = chosen.value.get(review_item_id)
            if option_id is None:
                continue
            done = await self._executor.execute(DecideReviewCommand(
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
            done = await self._executor.execute(DecideReviewCommand(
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
                return meta.propagate()
            writer = self._executor.writer(uow, Context(Actor.SYSTEM, ctx.trigger_type, ctx.trigger_id), mode)
            ids: list[str] = []
            for question in plan.uncertain:
                candidates = list(question.candidate_ids)
                separate = dataclasses.replace(question.movement, separate_override=True,
                                               separate_from=list(dict.fromkeys([*question.movement.separate_from,
                                                                                 *candidates])))
                options = [{"id": "same" if len(candidates) == 1 else f"same_{n}", "label": "Same purchase",
                            "movement_id": candidate,
                            "operation": self._command_masker.mask(self._serializer.to_json(
                                AttachEvidenceCommand(movement_id=candidate, incoming=question.movement)))}
                           for n, candidate in enumerate(candidates, start=1)]
                options.append({"id": "separate", "label": "Separate purchase", "operation": self._command_masker.mask(
                    self._serializer.to_json(RegisterMovementsCommand(movements=[separate])))})
                incoming = self._command_masker.mask(self._serializer.to_json(
                    RegisterMovementsCommand(movements=[question.movement])))["movements"][0]
                item = self._review_items.uncertain_match(incoming, candidates, options,
                                                          meta.value.data_version + 1, ctx.trigger_id)
                added = await writer.add("review_items", item)   # DL-10: system record, audited
                if not added.is_success:
                    return added.propagate()
                ids.append(item.id)
            for movement in which:
                candidates = list(dict.fromkeys(movement.links_to))
                register = lambda links: self._command_masker.mask(self._serializer.to_json(  # noqa: E731
                    RegisterMovementsCommand(movements=[dataclasses.replace(movement, links_to=links)])))
                options = [{"id": f"link_{n}", "label": "For this one", "movement_id": candidate,
                            "operation": register([candidate])} for n, candidate in enumerate(candidates, start=1)]
                options.append({"id": "none", "label": "None of these", "operation": register([])})
                incoming = register([])["movements"][0]
                item = self._review_items.ambiguous_reference(incoming, candidates, options,
                                                              meta.value.data_version + 1, ctx.trigger_id)
                added = await writer.add("review_items", item)
                if not added.is_success:
                    return added.propagate()
                ids.append(item.id)
            for movement in unclear or []:
                def as_type(kind: MovementType) -> dict[str, Any]:
                    chosen = dataclasses.replace(movement, type=kind, type_status=ValueStatus.CONFIRMED,
                                                 suggested_category_id=movement.suggested_category_id
                                                 if kind is MovementType.EXPENSE else None)
                    return self._command_masker.mask(self._serializer.to_json(RegisterMovementsCommand(movements=[chosen])))
                options = [{"id": "as_expense", "label": "Expense", "operation": as_type(MovementType.EXPENSE)},
                           {"id": "as_income", "label": "Income", "operation": as_type(MovementType.INCOME)}]
                incoming = self._command_masker.mask(self._serializer.to_json(
                    RegisterMovementsCommand(movements=[movement])))["movements"][0]
                item = self._review_items.unclear_type(incoming, options, meta.value.data_version + 1, ctx.trigger_id)
                added = await writer.add("review_items", item)
                if not added.is_success:
                    return added.propagate()
                ids.append(item.id)
            group = OperationGroup(id=writer.group_id, label=None, actor=Actor.SYSTEM, mode=mode,
                                   at=self._clock.now())
            added_group = await uow.operation_groups.add(group)
            if not added_group.is_success:
                return added_group.propagate()
            open_count = await self._executor.open_review_count(uow)
            committed = await uow.commit()
            if not committed.is_success:
                return committed.propagate()
        await self._executor.publish(writer, committed.value, open_count)
        return Result.ok(ids)
