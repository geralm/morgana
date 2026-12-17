from __future__ import annotations

import dataclasses
import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from app.application.query.analysis_dataset import AnalysisDataset, Dataset
from app.application.query.analysis_filters import AnalysisFilters
from app.application.query.sandbox_tables import SandboxTable, SandboxTables
from app.domain.models.enums import MovementType, ValueStatus
from app.domain.models.movement import Item, Movement
from app.domain.rules.month_periods import Period
from app.domain.rules.price_basis import Basis, PriceBasis
from app.domain.rules.price_comparability import PriceComparability
from app.domain.rules.spending_rule import SpendingRule
from app.domain.rules.tag_palette import TagPalette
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
    item: Item | None = None


class QueryEngine:
    """Read-only figures for chat and dashboard alike (FR-ANA-4, FR-ANA-9). The LLM never computes them.

    `spending`: active expenses with counted values only (INV-2); transfers, income, refunds and reimbursements
    are never spending (INV-3). Net (default, FR-MOV-4) subtracts linked refunds and reimbursements; gross does
    not. With a category, tag or product filter, or grouped by category, it counts product lines (line total
    minus linked discount) with their share of refunds (DL-84); receipt-wide discounts are reported apart
    (data-schema.md §4).
    """

    GROUPS = ("month", "merchant", "account", "category", "top_category")
    RANK_BY = ("product", "merchant", "category", "top_category")
    ORDERS = ("date_desc", "date_asc", "amount_desc", "amount_asc")

    def __init__(self, units: IUnitOfWorkFactory, normalizer: TextNormalizer) -> None:
        self._dataset = AnalysisDataset(units, normalizer)
        self._tables = SandboxTables(self._dataset)
        self._norm = normalizer
        self._rule = SpendingRule()
        self._prices = PriceBasis()
        self._comparable = PriceComparability()

    async def spending(self, date_from: dt.date | None, date_to: dt.date | None,
                       filters: AnalysisFilters = AnalysisFilters(), group_by: str | None = None,
                       net: bool = True) -> Result[QueryResult, ErrorDetail]:
        if group_by is not None and group_by not in self.GROUPS:
            return self._invalid("Unknown grouping.", {"group_by": group_by, "allowed": list(self.GROUPS)})
        loaded = await self._dataset.load(date_from, date_to, filters, (MovementType.EXPENSE,))
        if not loaded.is_success:
            return loaded.propagate()
        return Result.ok(self._spending(loaded.value, loaded.value.movements, filters, group_by, net))

    def _spending(self, ds: Dataset, movements: list[Movement], filters: AnalysisFilters, group_by: str | None,
                  net: bool) -> QueryResult:
        parts, pending, unclassified, discounts = self._parts(ds, movements, filters, group_by in ("category", "top_category"))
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
        return QueryResult(rows, totals, "net" if net else "gross",
                           {"count": len(pending), "ids": pending}, ds.data_version, extra=extra)

    def _parts(self, ds: Dataset, movements: list[Movement], filters: AnalysisFilters,
               by_items: bool) -> tuple[list[_Part], list[str], list[str], int]:
        """Counted parts, pending record ids (FR-ANA-5), unclassified ids, and receipt discounts of the parts."""
        by_items = by_items or filters.item_level
        categories = self._dataset.expand(ds, filters.category_ids)
        uncategorized = dataclasses.replace(filters, category_ids=())
        parts: list[_Part] = []
        pending: list[str] = []
        unclassified: list[str] = []
        discounts = 0
        for m in movements:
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
                parts.append(_Part(m, item.category_id, amount, shares[item.id], item))
                used = True
            if used:
                discounts += ds.receipt_discounts.get(m.id, 0)
        return parts, pending, unclassified, discounts

    async def compare_periods(self, periods: list[Period], filters: AnalysisFilters = AnalysisFilters(),
                              group_by: str | None = None, net: bool = True,
                              metric: str = "spending") -> Result[QueryResult, ErrorDetail]:
        """Spending per period from one read, so every period has the same data version (FR-ANA-1, DL-88)."""
        if metric != "spending":
            return self._invalid("Unknown metric.", {"metric": metric, "allowed": ["spending"]})
        if not 1 <= len(periods) <= 24:
            return self._invalid("Compare between 1 and 24 periods.", {"periods": len(periods)})
        if group_by is not None and group_by not in self.GROUPS:
            return self._invalid("Unknown grouping.", {"group_by": group_by, "allowed": list(self.GROUPS)})
        loaded = await self._dataset.load(min(p.start for p in periods), max(p.end for p in periods), filters,
                                          (MovementType.EXPENSE,))
        if not loaded.is_success:
            return loaded.propagate()
        ds = loaded.value
        rows: list[dict[str, Any]] = []
        pending: list[str] = []
        for p in periods:
            inside = [m for m in ds.movements if m.date is None or p.start <= m.date <= p.end]
            r = self._spending(ds, inside, filters, group_by, net)
            rows.append({"period": p.label, "start": p.start.isoformat(), "end": p.end.isoformat(),
                         "partial": p.partial, **r.totals, "pending": r.excluded_pending["count"],
                         **({"groups": r.rows} if group_by else {})})
            pending += [i for i in r.excluded_pending["ids"] if i not in pending]
        return Result.ok(QueryResult(rows, {"periods": len(periods)}, "net" if net else "gross",
                                     {"count": len(pending), "ids": pending}, ds.data_version))

    async def rank(self, by: str, metric: str = "count", date_from: dt.date | None = None,
                   date_to: dt.date | None = None, filters: AnalysisFilters = AnalysisFilters(),
                   top_n: int = 10, net: bool = True) -> Result[QueryResult, ErrorDetail]:
        """Most frequent or most expensive products, shops or categories (DL-87). A product is its normalized text,
        or its equivalence group when it belongs to an active one (FR-CLS-9)."""
        if by not in self.RANK_BY or metric not in ("count", "amount") or not 1 <= top_n <= 100:
            return self._invalid("Rank by product, merchant, category or top_category; metric count or amount; "
                                 "top_n 1-100.", {"by": by, "metric": metric, "top_n": top_n})
        loaded = await self._dataset.load(date_from, date_to, filters, (MovementType.EXPENSE,))
        if not loaded.is_success:
            return loaded.propagate()
        ds = loaded.value
        if by != "product":
            r = self._spending(ds, ds.movements, filters, by, net)
            rows = [{"key": row["group"], "count": row["movements"], "amount_minor": row["amount_minor"]}
                    for row in r.rows]
            return Result.ok(QueryResult(self._top(rows, metric, top_n), r.totals, r.basis, r.excluded_pending,
                                         ds.data_version, extra={**r.extra, "by": by, "metric": metric}))
        with_products = [m for m in ds.movements if ds.items.get(m.id)]   # a movement without products ranks no product
        parts, pending, _, _ = self._parts(ds, with_products, filters, True)
        items = {i.id: (m, i) for m in ds.movements for i in ds.items.get(m.id, [])}
        products: dict[str, dict[str, Any]] = {}

        def product(item: Item) -> dict[str, Any]:
            norm = self._norm.normalize(item.original_text)
            group = ds.group_of_text.get(norm)
            key = f"group:{group}" if group else norm
            return products.setdefault(key, {"key": ds.groups[group].name if group else item.original_text,
                                             "equivalence_group_id": group, "texts": set(), "count": 0,
                                             "quantity": Decimal(0), "amount_minor": 0, "unread": 0,
                                             "tag_set": set()})

        for part in parts:
            if part.item is None:
                continue
            row = product(part.item)
            row["count"] += 1
            row["texts"].add(part.item.original_text)
            row["tag_set"] |= ds.item_tags.get(part.item.id, set())
            row["quantity"] += self._quantity(part.item)
            row["amount_minor"] += part.gross - (part.back if net else 0)
        amount_pending = [i for i in pending if i in items]
        for item_id in amount_pending:     # a line with an unread amount still counts as a purchase
            row = product(items[item_id][1])
            row["count"] += 1
            row["texts"].add(items[item_id][1].original_text)
            row["tag_set"] |= ds.item_tags.get(item_id, set())
            row["quantity"] += self._quantity(items[item_id][1])
            row["unread"] += 1             # FR-ANA-5: its amount is not in amount_minor; counted per product
        slots = TagPalette().slots(list(ds.categories.values()))
        # DL-150: whether a product has a hint (its exact text, FR-CLS-5) and which tags its lines carry
        rows = [{**{k: v for k, v in r.items() if k != "tag_set"}, "texts": sorted(r["texts"]),
                 "quantity": str(r["quantity"]), "hint": self._hint_of(ds, r["texts"]),
                 "tags": sorted(({"name": ds.categories[t].name, "slot": slots.get(t, 0)} for t in r["tag_set"]
                                 if t in ds.categories), key=lambda t: t["name"].casefold())}
                for r in products.values()]
        undated = [i for i in pending if i not in items]
        left_out = amount_pending if metric == "amount" else []
        return Result.ok(QueryResult(self._top(rows, metric, top_n), {"products": len(rows)}, "net" if net else "gross",
                                     {"count": len(left_out) + len(undated), "ids": left_out + undated},
                                     ds.data_version, extra={"by": by, "metric": metric}))

    def _hint_of(self, ds: Dataset, texts: set[str]) -> str | None:
        """The category of the active hint learned for one of the product's exact texts, or None."""
        for text in sorted(texts):
            category = ds.item_hints.get(self._norm.normalize(text))
            if category:
                return ds.category_path(category)
        return None

    async def price_history(self, basis: str = Basis.PAID_UNIT_PRICE.value, item_text: str | None = None,
                            equivalence_group_id: str | None = None, date_from: dt.date | None = None,
                            date_to: dt.date | None = None,
                            filters: AnalysisFilters = AnalysisFilters()) -> Result[QueryResult, ErrorDetail]:
        """Price of one product over time on a basis (FR-ANA-7, AC-9). A product is its exact normalized text or
        an equivalence group, never a similar name (FR-CLS-9). Lines lacking data are excluded and counted."""
        try:
            chosen = Basis(basis)
        except ValueError:
            return self._invalid("Unknown price basis.", {"basis": basis, "allowed": [b.value for b in Basis]})
        if (item_text is None) == (equivalence_group_id is None):
            return self._invalid("Give a product text or an equivalence group.", {})
        loaded = await self._dataset.load(date_from, date_to, filters, (MovementType.EXPENSE,))
        if not loaded.is_success:
            return loaded.propagate()
        ds = loaded.value
        if equivalence_group_id is not None:
            if equivalence_group_id not in ds.groups:
                return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "No such equivalence group.",
                                                                    {"equivalence_group_id": equivalence_group_id}))
            texts = {t for t, g in ds.group_of_text.items() if g == equivalence_group_id}
        else:
            texts = {self._norm.normalize(item_text or "")}
        lines = [(m, i) for m in ds.movements for i in ds.items.get(m.id, [])
                 if self._norm.normalize(i.original_text) in texts
                 and self._dataset.item_matches(ds, m, i, filters, self._dataset.expand(ds, filters.category_ids))]
        if not lines and item_text is not None:
            wanted = self._norm.normalize(item_text)
            similar = sorted({i.original_text for m in ds.movements for i in ds.items.get(m.id, [])
                              if wanted and wanted in self._norm.normalize(i.original_text)})[:10]
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail(
                "not_found", "No purchase with exactly this product text.", {"item_text": item_text,
                                                                            "texts_containing_it": similar}))
        rows: list[dict[str, Any]] = []
        pending: list[str] = []
        missing: list[str] = []
        reasons: dict[str, int] = {}
        for m, item in sorted(lines, key=lambda mi: (mi[0].date or dt.date.min, mi[1].position)):
            price = self._prices.price(item, chosen)
            if m.date is None or (not price.is_success and price.error_details.code == "pending"):
                pending.append(item.id)
            elif not price.is_success:
                missing.append(item.id)
                reasons[price.error_details.code] = reasons.get(price.error_details.code, 0) + 1
            else:
                rows.append({"date": m.date.isoformat(), "merchant": m.merchant, "text": item.original_text,
                             "price_minor": price.value, "movement_id": m.id, "item_id": item.id})
        prices = [r["price_minor"] for r in rows]
        totals = {"purchases": len(rows)}
        if prices:
            totals.update(first_minor=prices[0], last_minor=prices[-1], min_minor=min(prices), max_minor=max(prices))
        return Result.ok(QueryResult(rows, totals, chosen.value, {"count": len(pending), "ids": pending},
                                     ds.data_version, {"count": len(missing), "ids": missing, "reasons": reasons},
                                     extra={"texts": sorted(texts)}))

    async def price_changes(self, top_n: int = 5, date_from: dt.date | None = None, date_to: dt.date | None = None,
                            filters: AnalysisFilters = AnalysisFilters()) -> Result[QueryResult, ErrorDetail]:
        """DL-151, DL-153: products whose price changed, largest change in percent first, for the dashboard. A
        product is its exact text or its saved equivalence group (FR-CLS-9); the assistant groups name variants
        itself with `compare_prices`. Each comparison is like for like (`PriceComparability`)."""
        if not 1 <= top_n <= 50:
            return self._invalid("top_n 1-50.", {"top_n": top_n})
        loaded = await self._dataset.load(date_from, date_to, filters, (MovementType.EXPENSE,))
        if not loaded.is_success:
            return loaded.propagate()
        ds = loaded.value
        categories = self._dataset.expand(ds, filters.category_ids)
        products: dict[str, tuple[str, str | None, list[tuple[Movement, Item]]]] = {}
        for m in ds.movements:
            for item in ds.items.get(m.id, []):
                if not self._dataset.item_matches(ds, m, item, filters, categories):
                    continue
                norm = self._norm.normalize(item.original_text)
                group = ds.group_of_text.get(norm)
                key = f"group:{group}" if group else norm
                products.setdefault(key, (ds.groups[group].name if group else item.original_text, group, []))[2] \
                    .append((m, item))
        compared = self._compare(ds, products.values())
        rows = [r for r in compared.rows if r["status"] in ("up", "down")]
        rows.sort(key=lambda r: (-abs(Decimal(r["change_percent"])), r["key"]))
        totals = {"products_changed": len(rows), "not_comparable": compared.totals["not_comparable"]}
        return Result.ok(QueryResult(rows[:top_n], totals, "like_for_like", compared.excluded_pending,
                                     ds.data_version))

    async def compare_prices(self, products: list[tuple[str, list[str], str | None]], date_from: dt.date | None = None,
                             date_to: dt.date | None = None) -> Result[QueryResult, ErrorDetail]:
        """DL-153: price comparison for products the assistant grouped itself: each is a name, the exact receipt
        texts it judged to be that product (read names vary between receipts), and/or a saved equivalence group.
        Nothing is merged in the data (FR-CLS-9); the engine computes every figure (rule 2), like for like."""
        if not 1 <= len(products) <= 30:
            return self._invalid("Give 1-30 products.", {"products": len(products)})
        loaded = await self._dataset.load(date_from, date_to, AnalysisFilters(), (MovementType.EXPENSE,))
        if not loaded.is_success:
            return loaded.propagate()
        ds = loaded.value
        by_text: dict[str, list[tuple[Movement, Item]]] = {}
        for m in ds.movements:
            for item in ds.items.get(m.id, []):
                by_text.setdefault(self._norm.normalize(item.original_text), []).append((m, item))
        wanted: list[tuple[str, str | None, list[tuple[Movement, Item]]]] = []
        unknown: list[str] = []
        for name, texts, group_id in products:
            norms = {self._norm.normalize(t) for t in texts if t.strip()}
            if group_id:
                if group_id not in ds.groups:
                    return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "No such equivalence group.",
                                                                        {"equivalence_group_id": group_id}))
                norms |= {t for t, g in ds.group_of_text.items() if g == group_id}
            unknown += [t for t in texts if t.strip() and self._norm.normalize(t) not in by_text]
            wanted.append((name, group_id, [line for n in sorted(norms) for line in by_text.get(n, [])]))
        compared = self._compare(ds, wanted)
        return Result.ok(QueryResult(compared.rows, compared.totals, "like_for_like", compared.excluded_pending,
                                     ds.data_version, extra={"texts_not_found": sorted(set(unknown))}))

    def _compare(self, ds: Dataset, products: Any) -> QueryResult:
        """For each product: its latest purchase with a readable price against the most recent earlier purchase
        that is comparable to it (DL-153). Unreadable prices are left out and counted (FR-ANA-5)."""
        rows: list[dict[str, Any]] = []
        pending: list[str] = []
        not_comparable = 0
        for name, group_id, lines in products:
            readable: list[tuple[Movement, Item]] = []
            for m, item in lines:
                if m.date is None or not self._prices.price(item, Basis.PAID_UNIT_PRICE).is_success:
                    pending.append(item.id)
                else:
                    readable.append((m, item))
            readable.sort(key=lambda mi: (mi[0].date, mi[0].id, mi[1].position))
            row: dict[str, Any] = {"key": name, "equivalence_group_id": group_id,
                                   "texts": sorted({i.original_text for _, i in lines}),
                                   "hint": self._hint_of(ds, {i.original_text for _, i in lines}),
                                   "purchases": len(readable)}
            if len(readable) < 2:
                rows.append({**row, "status": "not_found" if not lines else "single_purchase"})
                continue
            last_m, last_i = readable[-1]
            pair = None
            for before_m, before_i in reversed(readable[:-1]):
                basis = self._comparable.basis(before_i, last_i)
                if basis is None:
                    continue
                before, last = self._prices.price(before_i, basis), self._prices.price(last_i, basis)
                if before.is_success and last.is_success and before.value:
                    pair = (basis, before_m, before_i, before.value, last.value)
                    break
            if pair is None:
                not_comparable += 1
                rows.append({**row, "status": "not_comparable"})
                continue
            basis, before_m, before_i, before, last = pair
            percent = (Decimal(last - before) * 100 / Decimal(before)).quantize(Decimal("0.1"))
            rows.append({**row, "status": "up" if last > before else "down" if last < before else "unchanged",
                         "basis": basis.value,
                         "before_minor": before, "before_date": before_m.date.isoformat(),
                         "before_merchant": before_m.merchant, "before_text": before_i.original_text,
                         "last_minor": last, "last_date": last_m.date.isoformat(), "last_merchant": last_m.merchant,
                         "last_text": last_i.original_text,
                         "change_minor": last - before, "change_percent": str(percent)})
        return QueryResult(rows, {"products": len(rows), "not_comparable": not_comparable}, "like_for_like",
                           {"count": len(pending), "ids": pending})

    async def movements(self, date_from: dt.date | None = None, date_to: dt.date | None = None,
                        filters: AnalysisFilters = AnalysisFilters(), order: str = "date_desc", offset: int = 0,
                        limit: int = 50) -> Result[QueryResult, ErrorDetail]:
        """Records in the filter, one page at a time (operations.md §8). A listing: values with their status,
        no sums."""
        if order not in self.ORDERS or offset < 0 or not 1 <= limit <= 500:
            return self._invalid("Unknown order or page.", {"order": order, "allowed": list(self.ORDERS)})
        loaded = await self._dataset.load(date_from, date_to, filters, filters.types)
        if not loaded.is_success:
            return loaded.propagate()
        ds = loaded.value
        categories = self._dataset.expand(ds, filters.category_ids)
        kept = [m for m in ds.movements if not filters.item_level
                or any(self._dataset.item_matches(ds, m, i, filters, categories) for i in ds.items.get(m.id, []))
                or (not ds.items.get(m.id) and self._dataset.item_matches(ds, m, None, filters, categories))]
        field, reverse = ("date", order == "date_desc") if order.startswith("date") else ("amount_minor", order == "amount_desc")
        known = sorted((m for m in kept if getattr(m, field) is not None), key=lambda m: (getattr(m, field), m.id),
                       reverse=reverse)
        ordered = known + [m for m in kept if getattr(m, field) is None]
        rows = [{"id": m.id, "date": m.date.isoformat() if m.date else None, "type": m.type.value,
                 "merchant": m.merchant, "amount_minor": m.amount_minor, "amount_status": m.amount_status.value,
                 "category": ds.category_path(m.category_id), "products": len(ds.items.get(m.id, [])),
                 "account": ds.accounts[m.account_id].name if m.account_id in ds.accounts else None,
                 "note": m.note, "decided_by": m.decided_by.value if m.decided_by else None}
                for m in ordered[offset:offset + limit]]
        return Result.ok(QueryResult(rows, {"count": len(kept)}, "listing", {}, ds.data_version,
                                     extra={"offset": offset, "limit": limit, "order": order}))

    async def table_for_sandbox(self, kind: str, date_from: dt.date | None = None, date_to: dt.date | None = None,
                                filters: AnalysisFilters = AnalysisFilters(),
                                columns: tuple[str, ...] = ()) -> Result[SandboxTable, ErrorDetail]:
        """operations.md §8: an input table for a custom calculation, under the same rules (FR-ANA-2, DL-131)."""
        return await self._tables.table(kind, date_from, date_to, filters, columns)

    @staticmethod
    def _quantity(item: Item) -> Decimal:
        """DL-85: no printed quantity is 1; an unread one adds nothing."""
        if item.quantity is None:
            return Decimal(0) if item.quantity_status is ValueStatus.PENDING else Decimal(1)
        return Decimal(item.quantity)

    @staticmethod
    def _top(rows: list[dict[str, Any]], metric: str, top_n: int) -> list[dict[str, Any]]:
        field = "count" if metric == "count" else "amount_minor"
        return sorted(rows, key=lambda r: (-r[field], str(r["key"])))[:top_n]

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
