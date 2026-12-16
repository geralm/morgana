from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from app.domain.models.enums import AuditAction, DecidedBy, Lifecycle, MovementType
from app.domain.models.filter import Filter, FilterOp
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass(frozen=True)
class MovementRow:
    """One movement as the assistant and the chat see it. Amounts in minor units; no totals (rule 2)."""

    id: str
    type: str
    date: dt.date | None
    date_status: str
    amount_minor: int | None
    amount_status: str
    merchant: str | None
    account: str | None
    counter_account: str | None
    note: str | None
    lifecycle: str
    category_id: str | None = None   # a movement without products (FR-CLS-3)
    category_source: str | None = None
    decided_by: str | None = None    # FR-MOD-5: "agent" when Automatic settled it on its own


@dataclass(frozen=True)
class MovementDetail:
    movement: MovementRow
    items: list[dict[str, Any]] = field(default_factory=list)
    links: list[dict[str, Any]] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    version: int = 1


class MovementQueries:
    """Read-only lookups for `list_movements` and `get_record` (agents.md §3). Figures such as totals
    belong to the query engine of Epic 7; this class only lists records."""

    MAX_ROWS = 50

    def __init__(self, units: IUnitOfWorkFactory) -> None:
        self._units = units

    async def list(self, date_from: dt.date | None = None, date_to: dt.date | None = None,
                   type: MovementType | None = None, include_deleted: bool = False,
                   limit: int = 20, decided_by: DecidedBy | None = None) -> Result[list[MovementRow], ErrorDetail]:
        where = Filter.all()
        if decided_by:
            where = where.and_("decided_by", FilterOp.EQ, decided_by)
        if not include_deleted:
            where = where.and_("lifecycle", FilterOp.EQ, Lifecycle.ACTIVE)
        if date_from:
            where = where.and_("date", FilterOp.GE, date_from)
        if date_to:
            where = where.and_("date", FilterOp.LE, date_to)
        if type:
            where = where.and_("type", FilterOp.EQ, type)
        async with self._units.read() as uow:
            found = await uow.movements.find(where, order_by=["-date", "-created_at"],
                                             limit=max(1, min(limit, self.MAX_ROWS)))
            accounts = await uow.accounts.find(Filter.all())
        if not found.is_success:
            return found.propagate()
        if not accounts.is_success:
            return accounts.propagate()
        names = {a.id: a.name for a in accounts.value}
        return Result.ok([self._row(m, names) for m in found.value])

    async def ids_matching(self, date_from: dt.date | None, date_to: dt.date | None,
                           type: MovementType | None) -> Result[list[str], ErrorDetail]:
        """Every active movement in the period (and of the type), for one bulk operation (FR-EDT-6, DL-105)."""
        where = Filter.all().and_("lifecycle", FilterOp.EQ, Lifecycle.ACTIVE)
        if date_from:
            where = where.and_("date", FilterOp.GE, date_from)
        if date_to:
            where = where.and_("date", FilterOp.LE, date_to)
        if type:
            where = where.and_("type", FilterOp.EQ, type)
        async with self._units.read() as uow:
            found = await uow.movements.find(where)
        return found if not found.is_success else Result.ok([m.id for m in found.value])

    async def get(self, movement_id: str) -> Result[MovementDetail, ErrorDetail]:
        async with self._units.read() as uow:
            movement = await uow.movements.get(movement_id)
            if not movement.is_success:
                return movement.propagate()
            if movement.value is None:
                return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Movement not found.", {"id": movement_id}))
            items = await uow.items.find(Filter.where(movement_id=movement_id), order_by=["position"])
            links_from = await uow.links.find(Filter.where(from_movement_id=movement_id, lifecycle=Lifecycle.ACTIVE))
            links_to = await uow.links.find(Filter.where(to_movement_id=movement_id, lifecycle=Lifecycle.ACTIVE))
            evidence = await uow.evidence.find(Filter.where(movement_id=movement_id))
            accounts = await uow.accounts.find(Filter.all())
            ids = [e.id for e in evidence.value] if evidence.is_success else []
            added = await uow.audit.find(Filter.where(record_type="evidence").and_("record_id", FilterOp.IN, ids)) \
                if ids else None
        for found in (items, links_from, links_to, evidence, accounts, added):
            if found is not None and not found.is_success:
                return found
        # FR-DUP-3, AC-3: the group that added each evidence row, so "those were two different purchases"
        # can undo an attach (undo_group) and register the input separately.
        groups = {a.record_id: a.operation_group_id for a in (added.value if added else [])
                  if a.action in (AuditAction.CREATE, AuditAction.RESTORE)}
        names = {a.id: a.name for a in accounts.value}
        m = movement.value
        return Result.ok(MovementDetail(
            movement=self._row(m, names),
            items=[{"id": i.id, "position": i.position, "text": i.original_text, "line_total_minor": i.line_total_minor,
                    "line_total_status": i.line_total_status.value if i.line_total_status else None,
                    "category_id": i.category_id,
                    # FR-ANA-6: how the category was set (hint, agent_judgment, user_confirmed...) and by whom
                    "category_source": i.category_source.value if i.category_source else None,
                    "decided_by": i.decided_by.value if i.decided_by else None} for i in items.value],
            links=[{"id": link.id, "kind": link.kind.value, "from": link.from_movement_id, "to": link.to_movement_id}
                   for link in links_from.value + links_to.value],
            evidence=[{"document_id": e.document_id, "kind": e.kind.value, "field": e.field,
                       "added_in_group": groups.get(e.id)} for e in evidence.value],
            version=m.version))

    @staticmethod
    def _row(m: Any, names: dict[str, str]) -> MovementRow:
        return MovementRow(id=m.id, type=m.type.value, date=m.date, date_status=m.date_status.value,
                           amount_minor=m.amount_minor, amount_status=m.amount_status.value, merchant=m.merchant,
                           account=names.get(m.account_id), counter_account=names.get(m.counter_account_id),
                           note=m.note, lifecycle=m.lifecycle.value, category_id=m.category_id,
                           category_source=m.category_source.value if m.category_source else None,
                           decided_by=m.decided_by.value if m.decided_by else None)
