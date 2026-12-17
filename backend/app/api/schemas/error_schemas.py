from __future__ import annotations

from typing import Any

from app.api.schemas.api_model import ApiModel


class ApiError(ApiModel):
    """The api.md §1 error: a stable code, a readable message, and details for the code."""

    code: str
    message: str
    details: dict[str, Any]


class ApiErrorBody(ApiModel):
    """Every failure's body: `{"error": {...}}` (ResultHttpMapper)."""

    error: ApiError
