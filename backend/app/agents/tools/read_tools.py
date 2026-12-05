from __future__ import annotations

import datetime as dt
from dataclasses import asdict

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.agents.tools.tool_result import ToolResult
from app.agents.tools.turn_context import TurnContext
from app.application.classification.catalog_view import CatalogView
from app.application.query.candidate_finder import CandidateFinder
from app.application.query.movement_queries import MovementQueries
from app.application.query.analysis_filters import AnalysisFilters
from app.application.query.query_engine import QueryEngine
from app.domain.models.enums import MovementType
from app.shared.money_parser import MoneyParser


class ListMovementsArgs(BaseModel):
    date_from: dt.date | None = Field(default=None, description="First day, YYYY-MM-DD")
    date_to: dt.date | None = Field(default=None, description="Last day, YYYY-MM-DD")
    type: MovementType | None = None
    limit: int = Field(default=20, ge=1, le=50)


class GetRecordArgs(BaseModel):
    movement_id: str


class SpendingArgs(BaseModel):
    date_from: dt.date | None = Field(default=None, description="First day, YYYY-MM-DD")
    date_to: dt.date | None = Field(default=None, description="Last day, YYYY-MM-DD")
    text: str | None = Field(default=None, description="Words in the merchant, note or a product line, e.g. 'dinner'.")
    account: str | None = Field(default=None, description="An account name the user said.")
    group_by: str | None = Field(default=None, description="month, merchant or account")
    net: bool = Field(default=True, description="Net (default) subtracts linked refunds and reimbursements; "
                                                "false gives gross.")


class CandidatesArgs(BaseModel):
    text: str | None = Field(default=None, description="Words from the reference, e.g. 'dinner'.")
    type: MovementType | None = Field(default=MovementType.EXPENSE)
    date_from: dt.date | None = None
    date_to: dt.date | None = None
    limit: int = Field(default=5, ge=1, le=10)


class ReadTools:
    """`list_movements`, `get_record`, `query_spending`, `find_candidates`, `list_catalog` (agents.md §3, every mode).
    Every figure comes from the query engine (rule 2, FR-ANA-4); the model only repeats it."""

    def __init__(self, queries: MovementQueries, engine: QueryEngine, candidates: CandidateFinder,
                 money: MoneyParser, results: ToolResult, catalog: CatalogView) -> None:
        self._catalog = catalog
        self._queries = queries
        self._engine = engine
        self._candidates = candidates
        self._money = money
        self._results = results

    def tools(self, turn: TurnContext) -> list[BaseTool]:
        currency = turn.facts.home_currency

        async def list_movements(date_from: dt.date | None = None, date_to: dt.date | None = None,
                                 type: MovementType | None = None, limit: int = 20) -> str:
            rows = await self._queries.list(date_from, date_to, type, limit=limit)
            if not rows.is_success:
                return self._results.failure(rows.error_details)
            return self._results.dump({"currency": currency, "movements": [
                {**asdict(r), "amount": self._amount(r.amount_minor, currency)} for r in rows.value]})

        async def get_record(movement_id: str) -> str:
            detail = await self._queries.get(movement_id)
            if not detail.is_success:
                return self._results.failure(detail.error_details)
            value = asdict(detail.value)
            value["movement"]["amount"] = self._amount(detail.value.movement.amount_minor, currency)
            return self._results.dump(value)

        async def query_spending(date_from: dt.date | None = None, date_to: dt.date | None = None,
                                 text: str | None = None, account: str | None = None,
                                 group_by: str | None = None, net: bool = True) -> str:
            result = await self._engine.spending(date_from, date_to, AnalysisFilters(account=account, text=text), group_by, net)
            if not result.is_success:
                return self._results.failure(result.error_details)
            q = result.value
            return self._results.dump({
                "currency": currency, "basis": q.basis, "movements": q.totals["movements"],
                "total": self._amount(q.totals["amount_minor"], currency),
                "gross": self._amount(q.totals["gross_minor"], currency),
                "refunded_or_reimbursed": self._amount(q.totals["linked_back_minor"], currency),
                "rows": [{"group": r["group"], "total": self._amount(r["amount_minor"], currency),
                          "movements": r["movements"]} for r in q.rows],
                "left_out_pending": q.excluded_pending["count"]})

        async def find_candidates(text: str | None = None, type: MovementType | None = MovementType.EXPENSE,
                                  date_from: dt.date | None = None, date_to: dt.date | None = None,
                                  limit: int = 5) -> str:
            found = await self._candidates.find(text, type, date_from, date_to, limit)
            if not found.is_success:
                return self._results.failure(found.error_details)
            return self._results.dump({"currency": currency, "candidates": [
                {**asdict(c), "amount": self._amount(c.amount_minor, currency)} for c in found.value]})

        async def list_catalog() -> str:
            found = await self._catalog.for_agent()
            if not found.is_success:
                return self._results.failure(found.error_details)
            return self._results.dump(asdict(found.value))

        return [
            StructuredTool.from_function(
                coroutine=list_catalog, name="list_catalog",
                description="The active categories and tags with their ids (the only ones you may assign), and "
                            "the equivalence groups (products the owner treats as one)."),
            StructuredTool.from_function(
                coroutine=query_spending, name="query_spending", args_schema=SpendingArgs,
                description="Spending (expenses only) for a period, optionally by words, account, or grouped. "
                            "Net by default. Use it for every total you state."),
            StructuredTool.from_function(
                coroutine=find_candidates, name="find_candidates", args_schema=CandidatesArgs,
                description="Movements a reference like 'the last dinner' may mean, newest first."),
            StructuredTool.from_function(
                coroutine=list_movements, name="list_movements", args_schema=ListMovementsArgs,
                description="List movements, newest first, optionally by date range and type. "
                            "Returns records only, never totals. Use it to find a movement the user refers to."),
            StructuredTool.from_function(
                coroutine=get_record, name="get_record", args_schema=GetRecordArgs,
                description="Get one movement with its items, links, evidence and version."),
        ]

    def _amount(self, minor: int | None, currency: str) -> str | None:
        if minor is None:
            return None
        text = self._money.to_text(minor, currency)
        return text.value if text.is_success else None
