from __future__ import annotations

from typing import Any

from app.api.schemas.api_model import ApiModel


class FeedbackStatus(ApiModel):
    """Whether this instance can send feedback (DL-175): off when no relay address is configured."""

    available: bool


class FeedbackSent(ApiModel):
    sent: bool


class DiagnosticsPreview(ApiModel):
    """DL-178: the anonymous usage details a feedback send would add now (docs/DIAGNOSTICS.md); counts only."""

    diagnostics: dict[str, Any]
