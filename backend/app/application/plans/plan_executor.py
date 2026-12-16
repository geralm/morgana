from __future__ import annotations

import logging
from typing import Any

from app.application.conversation.conversation_store import ConversationStore
from app.application.operations.commands.catalog import UpdateSettingsCommand
from app.application.operations.commands.command_serializer import CommandSerializer
from app.application.operations.commands.plans import InvalidatePlanStepCommand, RecordPlanOutcomeCommand
from app.application.operations.context import Context, OperationStatus
from app.application.operations.operations_service import OperationsService
from app.application.plans.plan_decisions import PlanDecisions
from app.application.plans.plan_targets import PlanTargets
from app.application.reports.completion_report import CompletionReport
from app.application.review.card_text import CardText
from app.application.review.review_queries import ReviewQueries
from app.domain.models.enums import Actor, MessageRole, Mode, PlanStatus, TriggerType
from app.domain.models.events import DomainEvent, EventType
from app.domain.models.plan import Plan
from app.ports.events import IEventBus
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.currency_catalog import CurrencyCatalog
from app.shared.id_generator import IdGenerator
from app.shared.result import ErrorDetail, Result

_logger = logging.getLogger("app.plans")


class PlanExecutor:
    """Runs an approved plan (FR-MOD-2–4, OPS-2, operations.md §2). The chosen mode is saved first and stays
    (FR-MOD-4). Then each step, in order: a step needing one that did not run is skipped and listed; a step whose
    records changed since the plan becomes a `plan_step_invalidated` card (FR-MOD-3); the others run exactly as
    written, as `plan_executor` under the chosen mode, so Automatic commits them (deciding as the agent would) and
    Pilot turns each into an approval card. An assistant message then says how it went, with the completion report
    in Automatic (DL-114)."""

    def __init__(self, units: IUnitOfWorkFactory, operations: OperationsService, decisions: PlanDecisions,
                 targets: PlanTargets, serializer: CommandSerializer, report: CompletionReport, cards: ReviewQueries,
                 conversation: ConversationStore, events: IEventBus, ids: IdGenerator,
                 currencies: CurrencyCatalog) -> None:
        self._units = units
        self._operations = operations
        self._decisions = decisions
        self._targets = targets
        self._serializer = serializer
        self._report = report
        self._cards = cards
        self._conversation = conversation
        self._events = events
        self._ids = ids
        self._currencies = currencies

    async def execute(self, plan_id: str, card_version: int, mode: Mode,
                      owner: Actor = Actor.USER_CHAT) -> Result[dict[str, Any], ErrorDetail]:
        current = await self._decisions.current(plan_id, card_version)
        if not current.is_success:
            return current.propagate()
        plan = current.value
        switched = await self._operations.execute(UpdateSettingsCommand(mode=mode),
                                                  Context(owner, TriggerType.PLAN, plan.id))   # FR-MOD-4
        if not switched.is_success:
            return switched.propagate()
        ctx = Context(Actor.PLAN_EXECUTOR, TriggerType.PLAN, plan.id)
        states: dict[str, str] = {}
        steps: list[dict[str, Any]] = []
        card_ids: list[str] = []
        for step in plan.steps_json:
            outcome = await self._run_step(plan, step, states, ctx)
            states[step["step_id"]] = outcome["status"]
            card_ids += outcome.get("review_item_ids", [])
            steps.append(outcome)
        status = PlanStatus.EXECUTED if all(s["status"] == "done" for s in steps) else PlanStatus.PARTIALLY_EXECUTED
        recorded = await self._operations.execute(RecordPlanOutcomeCommand(
            plan_id=plan.id, status=status, outcome={"mode": mode.value, "steps": steps}), ctx)
        if not recorded.is_success:
            return recorded.propagate()
        _logger.info("plan_executed", extra={"fields": {"plan_id": plan.id, "mode": mode.value, "status": status.value,
                                                         "steps": len(steps)}})
        message_id = await self._tell(plan, mode, steps, card_ids)
        card = await self._cards.card(plan.id)
        if not card.is_success:
            return card.propagate()
        return Result.ok({"cards": [card.value], "mode": mode.value, "message_id": message_id})

    async def _run_step(self, plan: Plan, step: dict[str, Any], states: dict[str, str],
                        ctx: Context) -> dict[str, Any]:
        out: dict[str, Any] = {"step_id": step["step_id"]}
        missing = [d for d in step.get("depends_on", []) if states.get(d) != "done"]
        if missing:   # OPS-2: it needs a step that did not run
            return {**out, "status": "skipped", "because": missing}
        async with self._units.read() as uow:
            now = await self._targets.versions(uow, step["command"])
        if not now.is_success:
            return {**out, "status": "failed", "code": now.error_details.code}
        changed = PlanTargets.changed(step.get("targets", {}), now.value)
        if changed:   # FR-MOD-3: re-checked against current data
            card = await self._operations.execute(InvalidatePlanStepCommand(
                plan_id=plan.id, step_id=step["step_id"], changed_ids=changed), ctx)
            if not card.is_success:
                return {**out, "status": "failed", "code": card.error_details.code}
            return {**out, "status": "invalidated", "review_item_ids": [card.value.details["review_item_id"]]}
        command = self._serializer.from_json(step["command"])
        result = await self._operations.execute(command.value, ctx) if command.is_success else command
        if not result.is_success:
            return {**out, "status": "failed", "code": result.error_details.code}
        value = result.value
        return {**out, "status": "done", "result": value.status.value, "group_id": value.group_id,
                "review_item_ids": list(value.review_item_ids)}

    async def _tell(self, plan: Plan, mode: Mode, steps: list[dict[str, Any]], card_ids: list[str]) -> str | None:
        """DL-114: what ran, what became a card, what was skipped; in Automatic, the completion report."""
        async with self._units.read() as uow:
            settings = await uow.settings.get()
        s = settings.value if settings.is_success else None
        t = CardText(s.language if s else "en", s.home_currency if s else None, self._currencies)
        lines = {step["step_id"]: step.get("description", step["step_id"]) for step in plan.steps_json}
        done = [x for x in steps if x["status"] == "done"]
        proposed = [x for x in done if x.get("result") == OperationStatus.PROPOSED.value]
        text = [t.t(f"plan.outcome.{mode.value}")]
        if len(done) - len(proposed):
            text.append(t.t("plan.outcome.ran", count=str(len(done) - len(proposed))))
        if proposed:
            text.append(t.t("plan.outcome.proposed", count=str(len(proposed))))
        for x in steps:
            if x["status"] == "invalidated":
                text.append(t.t("plan.outcome.invalidated", step=lines[x["step_id"]]))
            elif x["status"] == "skipped":
                text.append(t.t("plan.outcome.skipped", step=lines[x["step_id"]],
                                needs=", ".join(lines.get(d, d) for d in x["because"])))
            elif x["status"] == "failed":
                text.append(t.t("plan.outcome.failed", step=lines[x["step_id"]], code=x["code"]))
        attachments: list[dict[str, Any]] = []
        if mode is Mode.AUTOMATIC:
            report = await self._report.build(plan.id)
            if report.is_success and report.value is not None:
                attachments.append(report.value)
        message_id = self._ids.new_id()
        ids = list(dict.fromkeys(card_ids))
        stored = await self._conversation.add(message_id, MessageRole.ASSISTANT, "\n".join(text), cards=ids,
                                              attachments=attachments)
        if not stored.is_success:
            return None
        cards = await self._cards.cards(ids)
        await self._events.publish(DomainEvent(EventType.MESSAGE_DONE, {
            "message_id": message_id, "cards": cards.value if cards.is_success else [], "attachments": attachments}))
        return message_id
