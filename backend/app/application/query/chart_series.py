from __future__ import annotations

from typing import Any

from app.application.query.query_engine import QueryResult
from app.shared.result import ErrorDetail, ErrorType, Result


class ChartSeries:
    """A query result as chart-ready series (operations.md §8, FR-ANA-8). It copies the engine's figures into
    labels and values; it never computes a new one (FR-ANA-4). Money values stay in minor units."""

    def of(self, kind: str, result: QueryResult, chart: str, title: str, currency: str) -> Result[dict[str, Any], ErrorDetail]:
        if chart not in ("bar", "line"):
            return self._refuse("Charts are bar or line.")
        unit = "money"
        if kind == "spending":
            if not result.rows:
                return self._refuse("Chart a grouped spending query (group_by month, merchant, category…).")
            labels = [r["group"] for r in result.rows]
            values = [r["amount_minor"] for r in result.rows]
        elif kind == "compare_periods":
            labels = [r["period"] for r in result.rows]
            values = [r["amount_minor"] for r in result.rows]
        elif kind == "rank":
            labels = [r["key"] for r in result.rows]
            unit = "count" if result.extra.get("metric") == "count" else "money"
            values = [r["count"] if unit == "count" else r["amount_minor"] for r in result.rows]
        elif kind == "price_history":
            labels = [r["date"] for r in result.rows]
            values = [r["price_minor"] for r in result.rows]
        else:
            return self._refuse("This result cannot be charted.")
        if not values:
            return self._refuse("There is nothing to chart.")
        return Result.ok({"type": "chart", "kind": chart, "title": title[:120], "unit": unit,
                          "currency": currency if unit == "money" else None, "labels": labels, "values": values,
                          "basis": result.basis, "pending": result.excluded_pending.get("count", 0),
                          "missing": result.excluded_missing_data.get("count", 0),
                          "data_version": result.data_version})

    @staticmethod
    def _refuse(message: str) -> Result[dict[str, Any], ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("not_chartable", message))
