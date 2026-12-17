from __future__ import annotations

import dataclasses
import datetime as dt
import functools
from typing import Any, Literal

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.agents.tools.tool_result import ToolResult
from app.agents.tools.turn_context import TurnContext
from app.application.query.analysis_filters import AnalysisFilters
from app.application.query.chart_series import ChartSeries
from app.application.query.excel_exporter import ExcelExporter
from app.application.query.query_engine import QueryEngine, QueryResult
from app.domain.models.enums import DecidedBy, MovementType
from app.domain.rules.month_periods import MonthPeriods, Period
from app.shared.money_parser import MoneyParser
from app.shared.result import ErrorDetail, ErrorType, Result


class FilterArgs(BaseModel):
    category_ids: list[str] = Field(default_factory=list, max_length=20, description=(
        "Category ids from list_catalog. A parent (e.g. Food) includes its subcategories."))
    tag_ids: list[str] = Field(default_factory=list, max_length=20, description="Tag ids from list_catalog.")
    merchant: str | None = Field(default=None, max_length=200, description="Words in the shop's name.")
    item_text: str | None = Field(default=None, max_length=200, description="Words in a product line.")
    text: str | None = Field(default=None, max_length=200,
                             description="Words in the merchant, note or a product line, e.g. 'dinner'.")
    account: str | None = Field(default=None, max_length=80, description="An account name the user said.")
    decided_by: DecidedBy | None = Field(default=None, description="'agent' for what the assistant decided.")

    def filters(self, types: tuple[MovementType, ...] = ()) -> AnalysisFilters:
        return AnalysisFilters(account=self.account, text=self.text, merchant=self.merchant, item_text=self.item_text,
                               category_ids=tuple(self.category_ids), tag_ids=tuple(self.tag_ids), types=types,
                               decided_by=self.decided_by)


class SpendingArgs(BaseModel):
    date_from: dt.date | None = Field(default=None, description="First day, YYYY-MM-DD")
    date_to: dt.date | None = Field(default=None, description="Last day, YYYY-MM-DD")
    filters: FilterArgs = Field(default_factory=FilterArgs)
    group_by: Literal["month", "merchant", "account", "category", "top_category"] | None = None
    net: bool = Field(default=True, description="Net (default) subtracts linked refunds and reimbursements; "
                                                "false gives gross.")


class PeriodArg(BaseModel):
    start: dt.date
    end: dt.date
    label: str | None = Field(default=None, max_length=40)


class CompareArgs(BaseModel):
    months: int | None = Field(default=None, ge=1, le=24, description=(
        "The last N calendar months, the current one included (marked partial)."))
    periods: list[PeriodArg] = Field(default_factory=list, max_length=24, description="Or explicit periods.")
    filters: FilterArgs = Field(default_factory=FilterArgs)
    group_by: Literal["merchant", "category", "top_category"] | None = None
    net: bool = True


class RankArgs(BaseModel):
    by: Literal["product", "merchant", "category", "top_category"] = "product"
    metric: Literal["count", "amount"] = Field(default="count", description="count: how often; amount: how much")
    top_n: int = Field(default=10, ge=1, le=50)
    date_from: dt.date | None = None
    date_to: dt.date | None = None
    filters: FilterArgs = Field(default_factory=FilterArgs)


class ProductToCompare(BaseModel):
    name: str = Field(max_length=80, description="A short name for the product, e.g. 'Greek yogurt'.")
    texts: list[str] = Field(default_factory=list, max_length=20, description=(
        "Every receipt text you judge to be this same product, exactly as rank or get_record shows them "
        "(read names vary: 'YOGUR GRIEGO', 'YOGUR GRIEG'). Include texts of different pack sizes too: the "
        "comparison handles sizes."))
    equivalence_group_id: str | None = Field(default=None, description="Or a saved equivalence group from list_catalog.")


class ComparePricesArgs(BaseModel):
    products: list[ProductToCompare] = Field(min_length=1, max_length=30)
    date_from: dt.date | None = None
    date_to: dt.date | None = None


class PriceArgs(BaseModel):
    item_text: str | None = Field(default=None, max_length=200, description=(
        "The product text exactly as printed (from rank or get_record). Not a similar name."))
    equivalence_group_id: str | None = Field(default=None, description="Or an equivalence group from list_catalog.")
    basis: Literal["paid_unit_price", "listed_unit_price", "per_package", "per_kg", "per_l"] = Field(
        default="paid_unit_price", description="Default paid_unit_price unless the owner asks for another.")
    date_from: dt.date | None = None
    date_to: dt.date | None = None


class ChartArgs(BaseModel):
    result_ref: str = Field(description="The result_ref of a query_spending (grouped), compare_periods, rank, "
                                        "price_history or run_python result of this turn.")
    kind: Literal["bar", "line"] = "bar"
    title: str = Field(min_length=1, max_length=120)
    label_column: str | None = Field(default=None, description="run_python rows only: the key holding each label.")
    value_column: str | None = Field(default=None, description="run_python rows only: the key holding each value.")
    unit: Literal["money", "count"] = Field(default="money", description=(
        "run_python only: money (values in cents of the home currency) or count."))


class ExportArgs(BaseModel):
    date_from: dt.date | None = None
    date_to: dt.date | None = None
    types: list[MovementType] = Field(default_factory=list, description="e.g. ['expense'] for 'all my expenses'; "
                                                                        "empty means every type.")
    filters: FilterArgs = Field(default_factory=FilterArgs)


class AnalysisTools:
    """`query_spending`, `compare_periods`, `rank`, `price_history`, `compare_prices` (DL-153), `make_chart`,
    `export_excel` (agents.md §3,
    every mode). Each figure is the engine's, formatted for reading; the model only repeats it (rule 2, FR-ANA-4).
    Charts and exports are attached to the reply (DL-83)."""

    def __init__(self, engine: QueryEngine, exporter: ExcelExporter, charts: ChartSeries, money: MoneyParser,
                 results: ToolResult) -> None:
        self._engine = engine
        self._exporter = exporter
        self._charts = charts
        self._money = money
        self._results = results

    def tools(self, turn: TurnContext) -> list[BaseTool]:
        currency = turn.facts.home_currency
        money = functools.partial(self._amount, currency=currency)

        async def query_spending(date_from: dt.date | None = None, date_to: dt.date | None = None,
                                 filters: FilterArgs | None = None, group_by: str | None = None,
                                 net: bool = True) -> str:
            f = filters or FilterArgs()
            found = await self._engine.spending(date_from, date_to, f.filters(), group_by, net)
            return self._answer(turn, "spending", found, lambda q: {
                "total": money(q.totals["amount_minor"]), "gross": money(q.totals["gross_minor"]),
                "refunded_or_reimbursed": money(q.totals["linked_back_minor"]), "movements": q.totals["movements"],
                "rows": [{"group": r["group"] if r["group"] is not None else "unclassified",
                          "total": money(r["amount_minor"]), "movements": r["movements"]} for r in q.rows]})

        async def compare_periods(months: int | None = None, periods: list[PeriodArg] | None = None,
                                  filters: FilterArgs | None = None, group_by: str | None = None,
                                  net: bool = True) -> str:
            chosen = self._periods(months, periods or [], turn.facts.today)
            if not chosen.is_success:
                return self._results.failure(chosen.error_details)
            found = await self._engine.compare_periods(chosen.value, (filters or FilterArgs()).filters(), group_by, net)
            return self._answer(turn, "compare_periods", found, lambda q: {"periods": [
                {"period": r["period"], "partial": r["partial"], "total": money(r["amount_minor"]),
                 "movements": r["movements"], "left_out_unread_values": r["pending"],
                 **({"groups": [{"group": g["group"] or "unclassified", "total": money(g["amount_minor"])}
                                for g in r["groups"]]} if "groups" in r else {})} for r in q.rows]})

        async def rank(by: str = "product", metric: str = "count", top_n: int = 10, date_from: dt.date | None = None,
                       date_to: dt.date | None = None, filters: FilterArgs | None = None) -> str:
            found = await self._engine.rank(by, metric, date_from, date_to, (filters or FilterArgs()).filters(), top_n)
            return self._answer(turn, "rank", found, lambda q: {"by": by, "metric": metric, "rows": [
                {"name": r["key"] if r["key"] is not None else "—", "times": r["count"],
                 "total": money(r["amount_minor"]),
                 **({"quantity": r["quantity"], "texts": r["texts"],
                     "purchases_with_unread_price": r["unread"]} if by == "product" else {})} for r in q.rows]})

        async def price_history(item_text: str | None = None, equivalence_group_id: str | None = None,
                                basis: str = "paid_unit_price", date_from: dt.date | None = None,
                                date_to: dt.date | None = None) -> str:
            found = await self._engine.price_history(basis, item_text, equivalence_group_id, date_from, date_to)
            return self._answer(turn, "price_history", found, lambda q: {
                "purchases": [{"date": r["date"], "merchant": r["merchant"], "text": r["text"],
                               "price": money(r["price_minor"])} for r in q.rows],
                **{k.removesuffix("_minor"): money(v) for k, v in q.totals.items() if k.endswith("_minor")},
                "left_out_missing_data": q.excluded_missing_data.get("count", 0),
                "missing_data_reasons": q.excluded_missing_data.get("reasons", {})})

        async def compare_prices(products: list[ProductToCompare], date_from: dt.date | None = None,
                                 date_to: dt.date | None = None) -> str:
            asked = [(p.name, p.texts, p.equivalence_group_id) for p in products]
            found = await self._engine.compare_prices(asked, date_from, date_to)

            def side(r: dict[str, Any], which: str) -> dict[str, Any]:
                return {"price": money(r[f"{which}_minor"]), "date": r[f"{which}_date"],
                        "shop": r[f"{which}_merchant"], "text": r[f"{which}_text"]}
            return self._answer(turn, "compare_prices", found, lambda q: {
                "products": [{"name": r["key"], "status": r["status"], "texts_found": r["texts"],
                              "readable_purchases": r["purchases"],
                              **({"basis": r["basis"], "before": side(r, "before"), "latest": side(r, "last"),
                                  "change": money(r["change_minor"]), "change_percent": r["change_percent"]}
                                 if "basis" in r else {})} for r in q.rows],
                "texts_not_found": q.extra.get("texts_not_found", [])})

        async def make_chart(result_ref: str, title: str, kind: str = "bar", label_column: str | None = None,
                             value_column: str | None = None, unit: str = "money") -> str:
            remembered = turn.outputs.results.get(result_ref)
            if remembered is None:
                return self._results.failure(ErrorDetail("not_found", "No result with that result_ref in this turn."))
            chart = (self._charts.of_rows(remembered[1], label_column, value_column, unit, kind, title, currency)
                     if remembered[0] == "custom" else self._charts.of(remembered[0], remembered[1], kind, title, currency))
            if not chart.is_success:
                return self._results.failure(chart.error_details)
            turn.outputs.attach(chart.value)
            return self._results.dump({"status": "attached", "note": "The chart is shown under your reply."})

        async def export_excel(date_from: dt.date | None = None, date_to: dt.date | None = None,
                               types: list[MovementType] | None = None, filters: FilterArgs | None = None) -> str:
            f = filters or FilterArgs()
            described = {k: str(v) for k, v in {**f.model_dump(exclude_none=True), "types": [t.value for t in types or []],
                         "date_from": date_from, "date_to": date_to}.items() if v not in ([], None)}
            analysis = f.filters(tuple(types or ()))
            ref = await self._exporter.export(date_from, date_to, dataclasses.replace(analysis, extra=described))
            if not ref.is_success:
                return self._results.failure(ref.error_details)
            r = ref.value
            turn.outputs.attach({"type": "export", "export_id": r.export_id, "filename": r.filename,
                                 "movements": r.movements, "products": r.products, "with_pending": r.with_pending})
            return self._results.dump({"status": "attached", "note": "A download link is shown under your reply.",
                                       "movements": r.movements, "products": r.products,
                                       "records_with_unread_values": r.with_pending})

        def tool(fn, name, schema, description):  # type: ignore[no-untyped-def]
            return StructuredTool.from_function(coroutine=fn, name=name, args_schema=schema, description=description)

        return [
            tool(query_spending, "query_spending", SpendingArgs,
                 "Spending (expenses only, net by default) for a period, optionally filtered and grouped. Use it for "
                 "every total you state. Grouped by category it counts product lines."),
            tool(compare_periods, "compare_periods", CompareArgs,
                 "Spending per period, e.g. the last 6 months of groceries (months=6)."),
            tool(rank, "rank", RankArgs,
                 "Most frequent (count) or most expensive (amount) products, shops or categories."),
            tool(price_history, "price_history", PriceArgs,
                 "Price of one product over time on a basis (default paid unit price)."),
            tool(compare_prices, "compare_prices", ComparePricesArgs,
                 "Did prices change? For products you grouped (receipt texts you judge to be the same product), "
                 "compares each one's latest purchase with the most recent comparable earlier one, like for like "
                 "(per kg, per litre, per piece or per unit paid)."),
            tool(make_chart, "make_chart", ChartArgs,
                 "Show a chart of a result from this turn, only when the owner asks for one (FR-ANA-8, DL-171)."),
            tool(export_excel, "export_excel", ExportArgs,
                 "Create an Excel file of the records (e.g. all expenses) and attach a download link."),
        ]

    def _answer(self, turn: TurnContext, kind: str, found: Result[QueryResult, ErrorDetail], shape: Any) -> str:
        """The engine's result for the model: figures as text, what was left out, and a ref for make_chart."""
        if not found.is_success:
            return self._results.failure(found.error_details)
        q = found.value
        out: dict[str, Any] = {"currency": turn.facts.home_currency, "basis": q.basis, **shape(q),
                               # records left out because a value could not be read (INV-2); never "awaiting approval"
                               "left_out_unread_values": q.excluded_pending.get("count", 0),
                               "result_ref": turn.outputs.remember(kind, q)}
        if "unclassified" in q.extra:
            out["left_out_unclassified"] = q.extra["unclassified"]["count"]
        if q.extra.get("receipt_discounts_minor"):
            out["receipt_discounts_not_in_categories"] = self._amount(q.extra["receipt_discounts_minor"],
                                                                      turn.facts.home_currency)
        return self._results.dump(out)

    @staticmethod
    def _periods(months: int | None, periods: list[PeriodArg], today: dt.date) -> Result[list[Period], ErrorDetail]:
        if (months is None) == (not periods):
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", "Give months or periods, not both."))
        if months is not None:
            return Result.ok(MonthPeriods().last(months, today))
        return Result.ok([Period(p.start, p.end, p.label or f"{p.start}..{p.end}", p.end > today) for p in periods])

    def _amount(self, minor: int | None, currency: str) -> str | None:
        if minor is None:
            return None
        text = self._money.to_text(minor, currency)
        return text.value if text.is_success else None
