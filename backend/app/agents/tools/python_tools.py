from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.agents.tools.analysis_tools import FilterArgs
from app.agents.tools.tool_result import ToolResult
from app.agents.tools.turn_context import TurnContext
from app.application.query.custom_result import CustomResult
from app.application.query.query_engine import QueryEngine
from app.domain.models.enums import MovementType
from app.ports.sandbox import ISandbox
from app.shared.result import ErrorDetail


class TableArgs(BaseModel):
    table: Literal["movements", "items"] = Field(description=(
        "movements: one row per movement (id, date, type, amount_minor, merchant, account, category, top_category, "
        "linked_back_minor). items: one row per product line (movement_id, date, merchant, text, quantity, "
        "unit_price_minor, line_total_minor, discount_minor, package_size_value, package_size_unit, category, "
        "top_category). Categories are on product lines: use items for anything by category."))
    date_from: dt.date | None = None
    date_to: dt.date | None = None
    types: list[MovementType] = Field(default_factory=list, description="Empty means expenses only.")
    filters: FilterArgs = Field(default_factory=FilterArgs)
    columns: list[str] = Field(default_factory=list, max_length=20, description="Empty means every column.")


class RunPythonArgs(BaseModel):
    tables: list[TableArgs] = Field(min_length=1, max_length=2, description="At most one of each table.")
    code: str = Field(min_length=1, max_length=8000, description=(
        "Python reading input.json ({'movements': [...], 'items': [...]}) and printing exactly one JSON value. "
        "Imports allowed: pandas, numpy, math, statistics, datetime, decimal, collections, itertools, json. "
        "Amounts are integers in cents; keep results in cents."))
    method: str = Field(min_length=1, max_length=600, description="In the owner's language: how it is calculated.")
    assumptions: list[str] = Field(default_factory=list, max_length=8,
                                   description="In the owner's language: what the calculation takes for granted.")


class PythonTools:
    """`run_python` (agents.md §3, every mode; FR-ANA-2–3): a question no fixed tool answers is computed by code
    the agent writes, over input tables from the query engine (`table_for_sandbox`, same rules), run only through
    `ISandbox` (rule 12). The code gets no paths and cannot write records. The reply carries a "custom calculation"
    attachment built from what this tool stored (method, assumptions, code), not from the model's words (DL-132)."""

    def __init__(self, engine: QueryEngine, sandbox: ISandbox, results: ToolResult) -> None:
        self._engine = engine
        self._sandbox = sandbox
        self._results = results

    def tools(self, turn: TurnContext) -> list[BaseTool]:
        async def run_python(tables: list[TableArgs], code: str, method: str,
                             assumptions: list[str] | None = None) -> str:
            kinds = [t.table for t in tables]
            if len(set(kinds)) != len(kinds):
                return self._results.failure(ErrorDetail("invalid_input", "Ask for each table at most once."))
            data: dict[str, list[dict[str, Any]]] = {}
            left_out: dict[str, int] = {}
            version = 0
            for t in tables:
                found = await self._engine.table_for_sandbox(t.table, t.date_from, t.date_to,
                                                             t.filters.filters(tuple(t.types)), tuple(t.columns))
                if not found.is_success:
                    return self._results.failure(found.error_details)
                data[t.table] = found.value.rows
                left_out[t.table] = found.value.excluded_pending.get("count", 0)
                version = max(version, found.value.data_version)
            ran = await self._sandbox.run(code, data)
            if not ran.ok:
                return self._results.dump({"status": "failed", "code": ran.error.value if ran.error else "code_error",
                                           "message": ran.detail, "note": "Fix the code and try again, or say the "
                                           "question cannot be answered."})
            turn.outputs.attach({"type": "custom_calculation", "method": method, "assumptions": list(assumptions or []),
                                 "code": code, "tables": [t.model_dump(mode="json", exclude_defaults=True) for t in tables],
                                 "rows": {k: len(v) for k, v in data.items()}, "left_out_pending": left_out})
            ref = turn.outputs.remember("custom", CustomResult(ran.result, sum(left_out.values()), version))
            return self._results.dump({"status": "done", "result": ran.result, "result_ref": ref,
                                       "rows_used": {k: len(v) for k, v in data.items()},
                                       "left_out_unread_values": left_out, "note": (
                                           "Amounts in the result are in cents of the home currency. Say this is a "
                                           "custom calculation, state the method and how many rows were left out "
                                           "for unread values. The label and the code are shown under your reply.")})

        return [StructuredTool.from_function(
            coroutine=run_python, name="run_python", args_schema=RunPythonArgs,
            description="Custom calculation in Python, only when no other analysis tool can answer (e.g. median, "
                        "weekday patterns, share of a total). Read-only.")]
