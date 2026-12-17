"""Handlers for links between a refund or reimbursement and its expense (FR-MOV-2, VAL-2)."""
from __future__ import annotations

from app.application.operations.commands.movements import LinkCommand, UnlinkCommand
from app.application.operations.handler_context import HandlerContext
from app.domain.models.enums import AuditAction, DecidedBy, Lifecycle, ValueStatus
from app.domain.models.filter import Filter
from app.domain.models.movement import Link
from app.shared.result import ErrorDetail, ErrorType, Result

_COUNTED = (ValueStatus.CONFIRMED, ValueStatus.USER_PROVIDED)


class LinkHandler:
    async def handle(self, command: LinkCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        source = await hc.require("movements", command.from_movement_id)
        if not source.is_success:
            return source.propagate()
        expense = await hc.require("movements", command.to_movement_id)
        if not expense.is_success:
            return expense.propagate()
        existing = await hc.uow.links.find(Filter.where(to_movement_id=expense.value.id, lifecycle=Lifecycle.ACTIVE))
        if not existing.is_success:
            return existing.propagate()
        already = 0
        for link in existing.value:
            if link.from_movement_id == source.value.id:
                return Result.fail(ErrorType.CONFLICT, ErrorDetail("already_linked", "These movements are already linked."))
            linked = await hc.require("movements", link.from_movement_id)
            if not linked.is_success:
                return linked.propagate()
            if linked.value.amount_minor is not None and linked.value.amount_status in _COUNTED:
                already += linked.value.amount_minor
        # DL-8: only the owner can confirm going over the limit; an agent's flag is ignored.
        confirmed = command.confirmed_over_limit and hc.is_owner
        valid = hc.validator.validate_link(command.kind, source.value, expense.value, already, confirmed)
        if not valid.is_success:
            return valid.propagate()
        now = hc.clock.now()
        link = Link(id=hc.ids.new_id(), kind=command.kind, from_movement_id=source.value.id,
                    to_movement_id=expense.value.id, decided_by=DecidedBy.USER if hc.is_owner and not hc.approved_proposal else DecidedBy.AGENT,
                    created_at=now, updated_at=now)
        added = await hc.writer.add("links", link, AuditAction.LINK)
        return added if not added.is_success else Result.ok(None)


class UnlinkHandler:
    async def handle(self, command: UnlinkCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        link = await hc.require("links", command.link_id)
        if not link.is_success:
            return link.propagate()
        if link.value.lifecycle is Lifecycle.DELETED:
            return Result.ok(None)
        done = await hc.writer.set_lifecycle("links", link.value, Lifecycle.DELETED, AuditAction.UNLINK)
        return done if not done.is_success else Result.ok(None)
