from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from app.application.query.analysis_dataset import AnalysisDataset, Dataset
from app.application.query.analysis_filters import AnalysisFilters
from app.domain.models.enums import MovementType
from app.domain.models.movement import Item, Movement
from app.domain.rules.spending_rule import SpendingRule
from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass(frozen=True)
class SandboxTable:
    """One input table for a custom calculation, and what was left out of it (FR-ANA-5)."""

    kind: str
    rows: list[dict[str, Any]]
    excluded_pending: dict[str, Any] = field(default_factory=dict)   # {"count", "ids"}
    data_version: int = 0


class SandboxTables:
    """`table_for_sandbox` (operations.md §8, DL-131): the rows a custom calculation may use, read with the query
    engine's rules: active records only; values counted only when confirmed or given by the owner (INV-2), a row
    with an unread date or amount left out and counted; expenses unless other types are asked (INV-3); amounts in
    minor units (rule 7); texts as stored, already masked (INV-10). No figure is computed here."""

    COLUMNS: dict[str, tuple[str, ...]] = {
        "movements": ("id", "date", "type", "amount_minor", "merchant", "account", "category", "top_category",
                      "linked_back_minor"),
        "items": ("movement_id", "date", "merchant", "text", "quantity", "unit_price_minor", "line_total_minor",
                  "discount_minor", "package_size_value", "package_size_unit", "category", "top_category"),
    }

    def __init__(self, dataset: AnalysisDataset) -> None:
        self._dataset = dataset
        self._rule = SpendingRule()

    async def table(self, kind: str, date_from: dt.date | None, date_to: dt.date | None,
                    filters: AnalysisFilters = AnalysisFilters(),
                    columns: tuple[str, ...] = ()) -> Result[SandboxTable, ErrorDetail]:
        known = self.COLUMNS.get(kind)
        if known is None:
            return self._invalid("Unknown table.", {"table": kind, "allowed": list(self.COLUMNS)})
        unknown = [c for c in columns if c not in known]
        if unknown:
            return self._invalid("Unknown columns.", {"columns": unknown, "allowed": list(known)})
        types = filters.types or (MovementType.EXPENSE,)
        loaded = await self._dataset.load(date_from, date_to, filters, types)
        if not loaded.is_success:
            return loaded.propagate()
        ds = loaded.value
        rows, pending = self._movements(ds, filters) if kind == "movements" else self._items(ds, filters)
        rows.sort(key=lambda r: (r["date"] or "", r.get("id") or r.get("movement_id") or "", r.get("text") or ""))
        wanted = columns or known
        return Result.ok(SandboxTable(kind, [{c: r[c] for c in wanted} for r in rows],
                                      {"count": len(pending), "ids": pending}, ds.data_version))

    def _movements(self, ds: Dataset, filters: AnalysisFilters) -> tuple[list[dict[str, Any]], list[str]]:
        categories = self._dataset.expand(ds, filters.category_ids)
        rows: list[dict[str, Any]] = []
        pending: list[str] = []
        for m in ds.movements:
            items = ds.items.get(m.id, [])
            if filters.item_level and not (any(self._dataset.item_matches(ds, m, i, filters, categories) for i in items)
                                           or (not items and self._dataset.item_matches(ds, m, None, filters, categories))):
                continue
            if m.date is None or m.amount_minor is None or not self._rule.counted(m.amount_status):
                pending.append(m.id)
                continue
            rows.append({"id": m.id, "date": m.date.isoformat(), "type": m.type.value, "amount_minor": m.amount_minor,
                         "merchant": self._value(m.merchant, m.merchant_status), **self._names(ds, m),
                         "category": ds.category_path(m.category_id), "top_category": ds.top_category(m.category_id),
                         "linked_back_minor": ds.linked_back.get(m.id, 0)})
        return rows, pending

    def _items(self, ds: Dataset, filters: AnalysisFilters) -> tuple[list[dict[str, Any]], list[str]]:
        categories = self._dataset.expand(ds, filters.category_ids)
        rows: list[dict[str, Any]] = []
        pending: list[str] = []
        for m in ds.movements:
            for item in ds.items.get(m.id, []):
                if not self._dataset.item_matches(ds, m, item, filters, categories):
                    continue
                if m.date is None or self._rule.item_amount(item) is None:
                    pending.append(item.id)
                    continue
                rows.append(self._item(ds, m, item))
        return rows, pending

    def _item(self, ds: Dataset, m: Movement, item: Item) -> dict[str, Any]:
        return {"movement_id": m.id, "date": m.date.isoformat() if m.date else None,
                "merchant": self._value(m.merchant, m.merchant_status), "text": item.original_text,
                "quantity": float(item.quantity) if item.quantity is not None
                and self._rule.counted(item.quantity_status) else None,
                "unit_price_minor": item.unit_price_minor if self._rule.counted(item.unit_price_status) else None,
                "line_total_minor": item.line_total_minor, "discount_minor": item.discount_minor or 0,
                "package_size_value": float(item.package_size_value) if item.package_size_value is not None else None,
                "package_size_unit": item.package_size_unit.value if item.package_size_unit else None,
                "category": ds.category_path(item.category_id), "top_category": ds.top_category(item.category_id)}

    def _value(self, value: Any, status: Any) -> Any:
        """A value not confirmed or given by the owner is shown as empty (INV-2, FR-EXT-4)."""
        return value if status is None or self._rule.counted(status) else None

    @staticmethod
    def _names(ds: Dataset, m: Movement) -> dict[str, Any]:
        account = ds.accounts.get(m.account_id or "")
        return {"account": account.name if account else None}

    @staticmethod
    def _invalid(message: str, details: dict[str, Any]) -> Result[Any, ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", message, details))
