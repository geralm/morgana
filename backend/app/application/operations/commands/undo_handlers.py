"""Handlers for undo_group and revert_record (FR-EDT-4, AC-6, OPS-3, DL-11)."""
from __future__ import annotations

import dataclasses

from app.application.operations.audited_writer import REPOSITORIES
from app.application.operations.commands.undo import RevertRecordCommand, UndoGroupCommand
from app.application.operations.handler_context import HandlerContext
from app.application.operations.undo_planner import UndoPlan, UndoPlanner
from app.domain.models.enums import Lifecycle
from app.shared.result import ErrorDetail, ErrorType, Result


class _PlanWriter:
    """Writes an undo plan through the audited writer, then re-validates restored movements (VAL-7)."""

    @staticmethod
    async def apply(plan: UndoPlan, hc: HandlerContext) -> Result[None, ErrorDetail]:
        for restore in plan.restores:
            if restore.record_type == "settings":
                done = await hc.writer.save_settings(restore.current, restore.target)
            elif restore.target is None:                     # DL-71: an added evidence row goes away
                done = await hc.writer.remove(REPOSITORIES[restore.record_type], restore.current)
            elif restore.current is None:                    # ...and comes back when that is undone
                done = await hc.writer.add(REPOSITORIES[restore.record_type], restore.target, restore.action)
            else:
                done = await hc.writer.update(REPOSITORIES[restore.record_type], restore.current, restore.target,
                                              restore.action)
            if not done.is_success:
                return done.propagate()
            if restore.record_type == "movement" and done.value.lifecycle is Lifecycle.ACTIVE:
                valid = await hc.validate(done.value)
                if not valid.is_success:
                    return valid.propagate()
        hc.report["skipped"] = list(plan.skipped)
        hc.report["conflicts"] = [f"{r.record_type}:{r.record_id}" for r in plan.conflicts]
        return Result.ok(None)


class UndoGroupHandler:
    def __init__(self, planner: UndoPlanner) -> None:
        self._planner = planner

    async def handle(self, command: UndoGroupCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        group = await hc.require("operation_groups", command.group_id)
        if not group.is_success:
            return group.propagate()
        if group.value.undone_by is not None:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("already_undone", "This change was already undone."))
        plan = await self._planner.plan_group(hc.uow, command.group_id)
        if not plan.is_success:
            return plan.propagate()
        if plan.value.conflicts and not command.preview and not (hc.is_owner and command.confirm_overwrite):
            # DL-11: later changes would be overwritten. The owner previews, then confirms; an agent proposes.
            return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                "undo_conflicts", "Undoing this would overwrite later changes; preview and confirm first.",
                {"records": [f"{r.record_type}:{r.record_id}" for r in plan.value.conflicts]}))
        applied = await _PlanWriter.apply(plan.value, hc)
        if not applied.is_success:
            return applied.propagate()
        marked = await hc.uow.operation_groups.update(dataclasses.replace(group.value, undone_by=hc.writer.group_id))
        return marked if not marked.is_success else Result.ok(None)


class RevertRecordHandler:
    def __init__(self, planner: UndoPlanner) -> None:
        self._planner = planner

    async def handle(self, command: RevertRecordCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        plan = await self._planner.plan_revert(hc.uow, command.record_type, command.record_id, command.to_version)
        if not plan.is_success:
            return plan.propagate()
        return await _PlanWriter.apply(plan.value, hc)
