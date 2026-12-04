from __future__ import annotations

import datetime as dt
from dataclasses import asdict

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.agents.tools.tool_result import ToolResult
from app.agents.tools.turn_context import TurnContext
from app.application.query.movement_queries import MovementQueries
from app.domain.models.enums import MovementType
from app.shared.money_parser import MoneyParser


class ListMovementsArgs(BaseModel):
    date_from: dt.date | None = Field(default=None, description="First day, YYYY-MM-DD")
    date_to: dt.date | None = Field(default=None, description="Last day, YYYY-MM-DD")
    type: MovementType | None = None
    limit: int = Field(default=20, ge=1, le=50)


class GetRecordArgs(BaseModel):
    movement_id: str


class ReadTools:
    """`list_movements`, `get_record` (agents.md §3, every mode). Lists records only; totals and
    analysis come from the query engine in Epic 7 (rule 2)."""

    def __init__(self, queries: MovementQueries, money: MoneyParser, results: ToolResult) -> None:
        self._queries = queries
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

        return [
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
