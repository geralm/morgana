from __future__ import annotations

from typing import Any

from app.application.query.custom_result import CustomResult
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

    def of_rows(self, calculation: CustomResult, label_column: str | None, value_column: str | None, unit: str,
                chart: str, title: str, currency: str) -> Result[dict[str, Any], ErrorDetail]:
        """A custom calculation's result as series (DL-171): one label and one value per row, copied as the sandbox
        printed them; nothing is added up or rounded here (FR-ANA-4). Rows are a list of objects, or one object of
        label → value. Values are whole numbers: cents of the home currency, or counts (rule 7)."""
        if chart not in ("bar", "line"):
            return self._refuse("Charts are bar or line.")
        if unit not in ("money", "count"):
            return self._refuse("The unit is money (cents) or count.")
        result = calculation.result
        if isinstance(result, dict) and result and all(not isinstance(v, (dict, list)) for v in result.values()):
            pairs = list(result.items())
        elif isinstance(result, list) and result and all(isinstance(r, dict) for r in result):
            if not label_column or not value_column:
                return self._refuse("Give label_column and value_column, two keys of the result's rows.")
            if any(label_column not in r or value_column not in r for r in result):
                return self._refuse(f"Every row needs \"{label_column}\" and \"{value_column}\".")
            pairs = [(r[label_column], r[value_column]) for r in result]
        else:
            return self._refuse("Chart a result that is a list of rows, or one object of label → value.")
        if any(isinstance(v, bool) or not isinstance(v, int) for _, v in pairs):
            return self._refuse("Chart values are whole numbers (cents or counts): round them in the code.")
        return Result.ok({"type": "chart", "kind": chart, "title": title[:120], "unit": unit,
                          "currency": currency if unit == "money" else None,
                          "labels": [None if label is None else str(label) for label, _ in pairs],
                          "values": [v for _, v in pairs], "basis": "custom", "pending": calculation.left_out,
                          "missing": 0, "data_version": calculation.data_version})

    @staticmethod
    def _refuse(message: str) -> Result[dict[str, Any], ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("not_chartable", message))
