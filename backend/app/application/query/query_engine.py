from __future__ import annotations

import dataclasses
import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from app.application.query.analysis_dataset import AnalysisDataset, Dataset
from app.application.query.analysis_filters import AnalysisFilters
from app.domain.models.enums import MovementType
from app.domain.models.movement import Movement
from app.domain.rules.spending_rule import SpendingRule
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.result import ErrorDetail, ErrorType, Result
from app.shared.text_normalizer import TextNormalizer


@dataclass(frozen=True)
class QueryResult:
    """operations.md §8: every result carries rows, totals, basis, what was left out, and the data version."""

    rows: list[dict[str, Any]]
    totals: dict[str, int]
    basis: str                                   # "net" | "gross" | a price basis
    excluded_pending: dict[str, Any] = field(default_factory=dict)        # {"count", "ids"}
    data_version: int = 0
    excluded_missing_data: dict[str, Any] = field(default_factory=dict)   # price bases: {"count", "ids", "reasons"}
    extra: dict[str, Any] = field(default_factory=dict)                   # e.g. unclassified, receipt discounts


@dataclass(frozen=True)
class _Part:
    """A counted piece of spending: a whole movement, or one product line with its share of refunds."""

    movement: Movement
    category_id: str | None
    gross: int
    back: int


class QueryEngine:
    """Read-only figures for chat and dashboard alike (FR-ANA-4, FR-ANA-9). The LLM never computes them.

    `spending`: active expenses with counted values only (INV-2); transfers, income, refunds and reimbursements
    are never spending (INV-3). Net (default, FR-MOV-4) subtracts linked refunds and reimbursements; gross does
    not. With a category, tag or product filter, or grouped by category, it counts product lines (line total
    minus linked discount) with their share of refunds (DL-84); receipt-wide discounts are reported apart
    (data-schema.md §4).
    """

    GROUPS = ("month", "merchant", "account", "category", "top_category")

    def __init__(self, units: IUnitOfWorkFactory, normalizer: TextNormalizer) -> None:
        self._dataset = AnalysisDataset(units, normalizer)
        self._rule = SpendingRule()

    async def spending(self, date_from: dt.date | None, date_to: dt.date | None,
                       filters: AnalysisFilters = AnalysisFilters(), group_by: str | None = None,
                       net: bool = True) -> Result[QueryResult, ErrorDetail]:
        if group_by is not None and group_by not in self.GROUPS:
            return self._invalid("Unknown grouping.", {"group_by": group_by, "allowed": list(self.GROUPS)})
        loaded = await self._dataset.load(date_from, date_to, filters, (MovementType.EXPENSE,))
        if not loaded.is_success:
            return loaded
        ds = loaded.value
        parts, pending, unclassified, discounts = self._parts(ds, filters, group_by)
        groups: dict[Any, dict[str, Any]] = {}
        for part in parts:
            row = groups.setdefault(self._group(part, group_by, ds),
                                    {"gross_minor": 0, "linked_back_minor": 0, "movements": set()})
            row["gross_minor"] += part.gross
            row["linked_back_minor"] += part.back
            row["movements"].add(part.movement.id)
        rows = [{"group": key, "gross_minor": r["gross_minor"], "linked_back_minor": r["linked_back_minor"],
                 "amount_minor": r["gross_minor"] - (r["linked_back_minor"] if net else 0),
                 "movements": len(r["movements"])}
                for key, r in sorted(groups.items(), key=lambda kv: (kv[0] is None, str(kv[0])))] if group_by else []
        gross = sum(p.gross for p in parts)
        back = sum(p.back for p in parts)
        totals = {"amount_minor": gross - back if net else gross, "gross_minor": gross, "linked_back_minor": back,
                  "movements": len({p.movement.id for p in parts})}
        extra: dict[str, Any] = {}
        if filters.category_ids:
            extra["unclassified"] = {"count": len(unclassified), "ids": unclassified}
        if discounts:
            extra["receipt_discounts_minor"] = discounts
        return Result.ok(QueryResult(rows, totals, "net" if net else "gross",
                                     {"count": len(pending), "ids": pending}, ds.data_version, extra=extra))

    def _parts(self, ds: Dataset, filters: AnalysisFilters,
               group_by: str | None) -> tuple[list[_Part], list[str], list[str], int]:
        """Counted parts, pending record ids (FR-ANA-5), unclassified ids, and receipt discounts of the parts."""
        by_items = filters.item_level or group_by in ("category", "top_category")
        categories = self._dataset.expand(ds, filters.category_ids)
        uncategorized = dataclasses.replace(filters, category_ids=())
        parts: list[_Part] = []
        pending: list[str] = []
        unclassified: list[str] = []
        discounts = 0
        for m in ds.movements:
            items = ds.items.get(m.id, [])
            back = ds.linked_back.get(m.id, 0)
            if not by_items or not items:
                if by_items and not self._dataset.item_matches(ds, m, None, filters, categories):
                    if filters.category_ids and m.category_id is None \
                            and self._dataset.item_matches(ds, m, None, uncategorized, categories):
                        unclassified.append(m.id)
                    continue
                if m.date is None or m.amount_minor is None or not self._rule.counted(m.amount_status):
                    pending.append(m.id)
                    continue
                parts.append(_Part(m, m.category_id, m.amount_minor, back))
                continue
            amounts = [self._rule.item_amount(i) for i in items]
            counted = [(i, a) for i, a in zip(items, amounts) if a is not None]
            shares = dict(zip((i.id for i, _ in counted), self._rule.allocate(back, [a for _, a in counted])))
            used = False
            for item, amount in zip(items, amounts):
                if not self._dataset.item_matches(ds, m, item, filters, categories):
                    if filters.category_ids and item.category_id is None \
                            and self._dataset.item_matches(ds, m, item, uncategorized, categories):
                        unclassified.append(item.id)
                    continue
                if m.date is None or amount is None:
                    pending.append(item.id)
                    continue
                parts.append(_Part(m, item.category_id, amount, shares[item.id]))
                used = True
            if used:
                discounts += ds.receipt_discounts.get(m.id, 0)
        return parts, pending, unclassified, discounts

    @staticmethod
    def _group(part: _Part, group_by: str | None, ds: Dataset) -> Any:
        m = part.movement
        if group_by == "month":
            return f"{m.date:%Y-%m}" if m.date else None
        if group_by == "merchant":
            return m.merchant
        if group_by == "account":
            account = ds.accounts.get(m.account_id or "")
            return account.name if account else None
        if group_by == "category":
            return ds.category_path(part.category_id)        # None: unclassified
        if group_by == "top_category":
            return ds.top_category(part.category_id)
        return "all"

    @staticmethod
    def _invalid(message: str, details: dict[str, Any]) -> Result[Any, ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", message, details))
