from __future__ import annotations

import dataclasses

from app.application.operations.commands.plans import InvalidatePlanStepCommand, RecordPlanOutcomeCommand
from app.application.operations.handler_context import HandlerContext
from app.application.review.review_item_factory import ReviewItemFactory
from app.shared.result import ErrorDetail, ErrorType, Result


class InvalidatePlanStepHandler:
    """FR-MOD-3, AC-8, DL-111: a step whose target records changed since the plan does not run; a card asks the owner
    ("Run as planned" runs the stored command as approved, "Leave it" drops it)."""

    def __init__(self, factory: ReviewItemFactory) -> None:
        self._factory = factory

    async def handle(self, command: InvalidatePlanStepCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        plan = await hc.require("plans", command.plan_id)
        if not plan.is_success:
            return plan.propagate()
        step = next((s for s in plan.value.steps_json if s.get("step_id") == command.step_id), None)
        if step is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "No such plan step."))
        meta = await hc.uow.meta.get()
        if not meta.is_success:
            return meta.propagate()
        item = self._factory.plan_step_invalidated(step["command"], plan.value.id, step["step_id"],
                                                   step.get("description", ""), list(command.changed_ids),
                                                   meta.value.data_version + 1, plan.value.message_id)
        added = await hc.writer.add("review_items", item)
        hc.report["review_item_id"] = item.id
        return added if not added.is_success else Result.ok(None)


class RecordPlanOutcomeHandler:
    """Stores how a plan ran (`status`, `outcome_json`); its card then shows it (DL-114)."""

    async def handle(self, command: RecordPlanOutcomeCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        plan = await hc.require("plans", command.plan_id)
        if not plan.is_success:
            return plan.propagate()
        updated = await hc.writer.update("plans", plan.value, dataclasses.replace(
            plan.value, status=command.status, outcome_json=command.outcome))
        return updated if not updated.is_success else Result.ok(None)
