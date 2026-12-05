from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from app.domain.models.enums import Lifecycle, MovementType, ValueStatus
from app.domain.models.filter import Filter, FilterOp
from app.domain.models.movement import Movement
from app.ports.persistence import IReadOnlyUnitOfWork, IUnitOfWorkFactory
from app.shared.result import ErrorDetail, ErrorType, Result
from app.shared.text_normalizer import TextNormalizer

_COUNTED = (ValueStatus.CONFIRMED, ValueStatus.USER_PROVIDED)   # INV-2


@dataclass(frozen=True)
class SpendingFilters:
    """DL-70, first version: account, and text found in the merchant, note or item text."""

    account: str | None = None     # an account id or name
    text: str | None = None


@dataclass(frozen=True)
class QueryResult:
    """operations.md §8: every result carries rows, totals, basis, what was left out, and the data version."""

    rows: list[dict[str, Any]]
    totals: dict[str, int]
    basis: str                                   # "net" | "gross"
    excluded_pending: dict[str, Any] = field(default_factory=dict)   # {"count", "ids"}
    data_version: int = 0


class QueryEngine:
    """Read-only figures for chat and dashboard alike (FR-ANA-4, FR-ANA-9). The LLM never computes them.

    `spending` (first version, Epic 5): active expenses with a counted amount (INV-2); transfers, income,
    refunds and reimbursements are never spending (INV-3). Net (default, FR-MOV-4) subtracts the refunds
    and reimbursements linked to each expense; gross does not.
    """

    GROUPS = ("month", "merchant", "account")

    def __init__(self, units: IUnitOfWorkFactory, normalizer: TextNormalizer) -> None:
        self._units = units
        self._norm = normalizer

    async def spending(self, date_from: dt.date | None, date_to: dt.date | None,
                       filters: SpendingFilters = SpendingFilters(), group_by: str | None = None,
                       net: bool = True) -> Result[QueryResult, ErrorDetail]:
        if group_by is not None and group_by not in self.GROUPS:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", "Unknown grouping.", {"group_by": group_by, "allowed": list(self.GROUPS)}))
        async with self._units.read() as uow:
            loaded = await self._load(uow, date_from, date_to, filters)
            meta = await uow.meta.get()
        if not loaded.is_success:
            return loaded
        if not meta.is_success:
            return meta
        expenses, linked_back, names = loaded.value
        counted = [m for m in expenses if m.amount_minor is not None and m.amount_status in _COUNTED]
        pending = [m.id for m in expenses if m not in counted]
        groups: dict[str, dict[str, int]] = {}
        gross = back = 0
        for m in counted:
            minus = linked_back.get(m.id, 0)
            gross += m.amount_minor or 0
            back += minus
            key = self._group(m, group_by, names)
            row = groups.setdefault(key, {"gross_minor": 0, "linked_back_minor": 0, "movements": 0})
            row["gross_minor"] += m.amount_minor or 0
            row["linked_back_minor"] += minus
            row["movements"] += 1
        rows = [{"group": key, **row, "amount_minor": row["gross_minor"] - (row["linked_back_minor"] if net else 0)}
                for key, row in sorted(groups.items())] if group_by else []
        totals = {"amount_minor": gross - back if net else gross, "gross_minor": gross, "linked_back_minor": back,
                  "movements": len(counted)}
        return Result.ok(QueryResult(rows, totals, "net" if net else "gross",
                                     {"count": len(pending), "ids": pending}, meta.value.data_version))

    async def _load(self, uow: IReadOnlyUnitOfWork, date_from: dt.date | None, date_to: dt.date | None,
                    filters: SpendingFilters) -> Result[tuple[list[Movement], dict[str, int], dict[str, str]], ErrorDetail]:
        where = Filter.where(lifecycle=Lifecycle.ACTIVE, type=MovementType.EXPENSE)
        if date_from:
            where = where.and_("date", FilterOp.GE, date_from)
        if date_to:
            where = where.and_("date", FilterOp.LE, date_to)
        accounts = await uow.accounts.find(Filter.all())
        if not accounts.is_success:
            return accounts
        if filters.account:
            wanted_account = self._norm.normalize(filters.account)
            account = next((a for a in accounts.value if a.id == filters.account
                            or self._norm.normalize(a.name) == wanted_account), None)
            if account is None:
                return Result.fail(ErrorType.NOT_FOUND, ErrorDetail(
                    "account_missing", "No account with that name.", {"account": filters.account}))
            where = where.and_("account_id", FilterOp.EQ, account.id)
        found = await uow.movements.find(where)
        if not found.is_success:
            return found
        expenses = [m for m in found.value if m.date is not None]
        if filters.text:
            items = await uow.items.find(Filter.where(lifecycle=Lifecycle.ACTIVE))
            if not items.is_success:
                return items
            wanted = self._norm.normalize(filters.text)
            with_item = {i.movement_id for i in items.value if wanted in self._norm.normalize(i.original_text)}
            expenses = [m for m in expenses if m.id in with_item
                        or wanted in self._norm.normalize(m.merchant or "") or wanted in self._norm.normalize(m.note or "")]
        links = await uow.links.find(Filter.where(lifecycle=Lifecycle.ACTIVE))
        if not links.is_success:
            return links
        sources = await uow.movements.find(Filter.where(lifecycle=Lifecycle.ACTIVE))
        if not sources.is_success:
            return sources
        amounts = {m.id: m.amount_minor for m in sources.value
                   if m.amount_minor is not None and m.amount_status in _COUNTED}
        linked_back: dict[str, int] = {}
        for link in links.value:   # FR-MOV-4: refunds and reimbursements linked to each expense
            if link.from_movement_id in amounts:
                linked_back[link.to_movement_id] = linked_back.get(link.to_movement_id, 0) + amounts[link.from_movement_id]
        return Result.ok((expenses, linked_back, {a.id: a.name for a in accounts.value}))

    @staticmethod
    def _group(m: Movement, group_by: str | None, names: dict[str, str]) -> str:
        if group_by == "month":
            return f"{m.date:%Y-%m}" if m.date else "?"
        if group_by == "merchant":
            return m.merchant or "—"
        if group_by == "account":
            return names.get(m.account_id, m.account_id)
        return "all"
