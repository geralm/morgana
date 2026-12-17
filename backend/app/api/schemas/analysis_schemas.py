from __future__ import annotations

from typing import Any

from app.api.schemas.api_model import ApiModel


class QueryAnswer(ApiModel):
    """A query-engine result (operations.md §8, FR-ANA-4): figures as the engine gives them, in minor units of
    `currency`. Rows differ per analysis, so they stay open maps."""

    currency: str | None
    rows: list[dict[str, Any]]
    totals: dict[str, Any]
    basis: str
    excluded_pending: dict[str, Any]
    data_version: int
    excluded_missing_data: dict[str, Any]
    extra: dict[str, Any]


class ExportAnswer(ApiModel):
    """An Excel export ready to download (DL-83)."""

    export_id: str
    filename: str
    movements: int
    products: int
    with_pending: int
    data_version: int
